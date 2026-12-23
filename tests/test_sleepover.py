"""Tests for sleepover.py. Standard library only:

    python3 -m unittest discover -s tests -v

Every test runs in a throwaway HOME and project folder, so nothing touches
your real Claude Code settings.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "sleepover.py")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load(path):
    return json.loads(read(path))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.claude = os.path.join(self.home, ".claude")
        self.project = os.path.join(self.tmp, "project")
        os.makedirs(self.claude)
        os.makedirs(os.path.join(self.project, ".git"))
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("SLEEPOVER_", "CLAUDE_"))}
        self.env["HOME"] = self.home
        self.env["USERPROFILE"] = self.home

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, *args, stdin="", env=None, cwd=None):
        e = dict(self.env)
        e.update(env or {})
        return subprocess.run([sys.executable, SCRIPT] + list(args), input=stdin,
                              capture_output=True, text=True, env=e, cwd=cwd or self.project)

    def kit(self, *parts):
        return os.path.join(self.claude, "sleepover", *parts)

    def save_usage(self, week=None, five=None, age=0, resets_in=3600):
        data = {"saved_at": time.time() - age}
        if week is not None:
            data["seven_day"] = {"used_percentage": week, "resets_at": time.time() + resets_in}
        if five is not None:
            data["five_hour"] = {"used_percentage": five, "resets_at": time.time() + resets_in}
        os.makedirs(self.kit(), exist_ok=True)
        with open(self.kit("usage.json"), "w") as f:
            json.dump(data, f)

    def pretool(self, tool="Bash", env=None, session="s1"):
        payload = {"session_id": session, "cwd": self.project, "hook_event_name": "PreToolUse",
                   "tool_name": tool, "tool_input": {}}
        r = self.run_cmd("hook-pretool", stdin=json.dumps(payload), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None


class TestInstall(Base):
    def test_install_merges_and_keeps_existing_settings(self):
        existing = {
            "model": "opus",
            "statusLine": {"type": "command", "command": "echo mine"},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo theirs"}]}]},
        }
        with open(os.path.join(self.claude, "settings.json"), "w") as f:
            json.dump(existing, f)
        r = self.run_cmd("install", "--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = load(os.path.join(self.claude, "settings.json"))
        self.assertEqual(s["model"], "opus")
        cmds = json.dumps(s["hooks"]["PreToolUse"])
        self.assertIn("echo theirs", cmds)
        self.assertIn("hook-pretool", cmds)
        self.assertIn("hook-session", json.dumps(s["hooks"]["SessionStart"]))
        self.assertIn("sleepover.py", s["statusLine"]["command"])
        cfg = load(self.kit("config.json"))
        self.assertEqual(cfg["chain_statusline"], "echo mine")
        self.assertTrue(os.path.exists(os.path.join(self.claude, "settings.json.before-sleepover")))
        for name in ("sleepover", "handoff", "devices"):
            skill = read(os.path.join(self.claude, "skills", name, "SKILL.md"))
            self.assertNotIn("{{SLEEPOVER}}", skill)
        self.assertIn("disable-model-invocation: true", read(os.path.join(self.claude, "skills", "sleepover", "SKILL.md")))
        self.assertIn("disable-model-invocation: true", read(os.path.join(self.claude, "skills", "devices", "SKILL.md")))
        self.assertNotIn("permissions", s)

    def test_install_twice_adds_hooks_once(self):
        self.run_cmd("install", "--yes")
        self.run_cmd("install", "--yes")
        s = load(os.path.join(self.claude, "settings.json"))
        self.assertEqual(json.dumps(s["hooks"]).count("hook-pretool"), 1)
        cfg = load(self.kit("config.json"))
        self.assertIsNone(cfg["chain_statusline"])

    def test_install_asks_first_and_no_means_nothing_changes(self):
        r = self.run_cmd("install", stdin="n\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nothing was changed", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.claude, "settings.json")))
        self.assertFalse(os.path.exists(self.kit()))

    def test_install_refuses_broken_settings(self):
        with open(os.path.join(self.claude, "settings.json"), "w") as f:
            f.write("{ not json")
        r = self.run_cmd("install", "--yes")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(read(os.path.join(self.claude, "settings.json")), "{ not json")

    def test_uninstall_restores_old_status_line(self):
        with open(os.path.join(self.claude, "settings.json"), "w") as f:
            json.dump({"statusLine": {"type": "command", "command": "echo mine"},
                       "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo keep"}]}]}}, f)
        self.run_cmd("install", "--yes")
        r = self.run_cmd("uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        s = load(os.path.join(self.claude, "settings.json"))
        self.assertEqual(s["statusLine"]["command"], "echo mine")
        self.assertNotIn("sleepover", json.dumps(s))
        self.assertIn("echo keep", json.dumps(s))
        self.assertFalse(os.path.exists(self.kit()))
        for name in ("sleepover", "handoff", "devices"):
            self.assertFalse(os.path.exists(os.path.join(self.claude, "skills", name)))

    def test_never_overwrites_a_users_skill_with_the_same_name(self):
        mine = os.path.join(self.claude, "skills", "handoff")
        os.makedirs(mine)
        with open(os.path.join(mine, "SKILL.md"), "w") as f:
            f.write("my handoff")
        r = self.run_cmd("install", "--yes")
        self.assertIn("sleepover-handoff", r.stdout)
        self.assertEqual(read(os.path.join(mine, "SKILL.md")), "my handoff")
        ours = read(os.path.join(self.claude, "skills", "sleepover-handoff", "SKILL.md"))
        self.assertIn("name: sleepover-handoff", ours)
        devices = read(os.path.join(self.claude, "skills", "devices", "SKILL.md"))
        self.assertIn("/sleepover-handoff", devices)
        self.assertNotIn("{{CMD", devices)
        self.run_cmd("install", "--yes")
        self.run_cmd("uninstall")
        self.assertEqual(read(os.path.join(mine, "SKILL.md")), "my handoff")
        self.assertFalse(os.path.exists(os.path.join(self.claude, "skills", "sleepover-handoff")))

    def test_upgrade_from_a_version_without_markers_reuses_the_folder(self):
        old = os.path.join(self.claude, "skills", "sleepover")
        os.makedirs(old)
        with open(os.path.join(old, "SKILL.md"), "w") as f:
            f.write('run "%s/.claude/sleepover/sleepover.py" on' % self.home)
        r = self.run_cmd("install", "--yes")
        self.assertNotIn("sleepover-kit", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(old, ".sleepover-installed")))

    def test_uninstall_keeps_a_kit_skill_you_edited(self):
        self.run_cmd("install", "--yes")
        path = os.path.join(self.claude, "skills", "sleepover", "SKILL.md")
        with open(path, "a") as f:
            f.write("\nmy own extra rule\n")
        r = self.run_cmd("uninstall")
        self.assertIn("edited", r.stdout)
        root = os.path.join(self.home, "sleepover-backups")
        stamp = os.listdir(root)[0]
        self.assertIn("my own extra rule", read(os.path.join(root, stamp, "skills", "sleepover", "SKILL.md")))

    def test_uninstall_leaves_settings_exactly_as_before(self):
        original = {"statusLine": {"type": "command", "command": "echo mine", "padding": 1}, "model": "opus"}
        with open(os.path.join(self.claude, "settings.json"), "w") as f:
            json.dump(original, f)
        self.run_cmd("install", "--yes")
        self.run_cmd("uninstall")
        self.assertEqual(load(os.path.join(self.claude, "settings.json")), original)
        self.assertFalse(os.path.exists(os.path.join(self.claude, "settings.json.before-sleepover")))
        root = os.path.join(self.home, "sleepover-backups")
        stamp = os.listdir(root)[0]
        self.assertTrue(os.path.exists(os.path.join(root, stamp, "settings.json.before-sleepover")))

    def test_uninstall_removes_settings_file_it_created(self):
        self.run_cmd("install", "--yes")
        self.assertTrue(os.path.exists(os.path.join(self.claude, "settings.json")))
        self.run_cmd("uninstall")
        self.assertFalse(os.path.exists(os.path.join(self.claude, "settings.json")))

    def test_auto_mode_is_opt_in_and_undone_on_uninstall(self):
        with open(os.path.join(self.claude, "settings.json"), "w") as f:
            json.dump({"permissions": {"defaultMode": "acceptEdits", "allow": ["Bash(ls)"]}}, f)
        r = self.run_cmd("install", "--yes", "--auto-mode")
        self.assertIn('defaultMode to "auto"', r.stdout)
        self.assertEqual(load(os.path.join(self.claude, "settings.json"))["permissions"]["defaultMode"], "auto")
        self.run_cmd("uninstall")
        perms = load(os.path.join(self.claude, "settings.json"))["permissions"]
        self.assertEqual(perms, {"defaultMode": "acceptEdits", "allow": ["Bash(ls)"]})


class TestStatusLine(Base):
    def test_saves_usage_and_prints_it(self):
        payload = {"cwd": self.project, "rate_limits": {
            "five_hour": {"used_percentage": 23.5, "resets_at": time.time() + 3600},
            "seven_day": {"used_percentage": 41.2, "resets_at": time.time() + 86400}}}
        r = self.run_cmd("statusline", stdin=json.dumps(payload))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5h 24%", r.stdout)
        self.assertIn("week 41%", r.stdout)
        saved = load(self.kit("usage.json"))
        self.assertEqual(saved["seven_day"]["used_percentage"], 41.2)

    def test_redraw_with_same_numbers_does_not_look_fresh(self):
        payload = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 50, "resets_at": 4102444800}}})
        self.run_cmd("statusline", stdin=payload)
        data = load(self.kit("usage.json"))
        data["saved_at"] -= 3600
        with open(self.kit("usage.json"), "w") as f:
            json.dump(data, f)
        self.run_cmd("statusline", stdin=payload)
        self.assertLess(load(self.kit("usage.json"))["saved_at"], time.time() - 3000)
        moved = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 51, "resets_at": 4102444800}}})
        self.run_cmd("statusline", stdin=moved)
        self.assertGreater(load(self.kit("usage.json"))["saved_at"], time.time() - 60)

    def test_no_rate_limits_still_prints(self):
        r = self.run_cmd("statusline", stdin=json.dumps({"cwd": self.project}))
        self.assertEqual(r.returncode, 0)
        self.assertIn("week ?", r.stdout)

    def test_can_add_usage_under_your_own_status_line(self):
        os.makedirs(self.kit())
        with open(self.kit("config.json"), "w") as f:
            json.dump({"chain_statusline": "echo mine", "statusline_append_usage": True}, f)
        payload = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 50, "resets_at": 4102444800}}})
        r = self.run_cmd("statusline", stdin=payload)
        self.assertEqual(r.stdout.splitlines(), ["mine", "5h ? · week 50%"])

    def test_chains_previous_status_line(self):
        os.makedirs(self.kit())
        with open(self.kit("config.json"), "w") as f:
            json.dump({"chain_statusline": "cat"}, f)
        payload = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 50, "resets_at": time.time() + 99}}})
        r = self.run_cmd("statusline", stdin=payload)
        self.assertEqual(r.stdout, payload)
        self.assertTrue(os.path.exists(self.kit("usage.json")))


class TestHooks(Base):
    def go_away(self):
        r = self.run_cmd("on")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_present_user_is_never_stopped_by_default(self):
        self.save_usage(week=99)
        self.assertIsNone(self.pretool())

    def test_question_is_parked_when_away(self):
        self.go_away()
        out = self.pretool(tool="AskUserQuestion")
        h = out["hookSpecificOutput"]
        self.assertEqual(h["permissionDecision"], "deny")
        self.assertIn("NEEDS-YOU.md", h["permissionDecisionReason"])

    def test_question_allowed_when_present(self):
        self.assertIsNone(self.pretool(tool="AskUserQuestion"))

    def test_stops_at_weekly_line_and_notes_it_once(self):
        self.go_away()
        self.save_usage(week=91)
        out = self.pretool()
        self.assertFalse(out["continue"])
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.pretool()
        text = read(os.path.join(self.project, "NEEDS-YOU.md"))
        self.assertEqual(text.count("sleepover stopped this session"), 1)

    def test_reserve_session_keeps_going(self):
        self.go_away()
        self.save_usage(week=95)
        self.assertIsNone(self.pretool(env={"SLEEPOVER_RESERVE": "1"}))

    def test_warns_once_before_the_line(self):
        self.go_away()
        self.save_usage(week=86)
        out = self.pretool()
        self.assertIn("additionalContext", out["hookSpecificOutput"])
        self.assertIsNone(self.pretool())

    def test_old_numbers_are_ignored(self):
        self.go_away()
        self.save_usage(week=99, age=31 * 60)
        self.assertIsNone(self.pretool())

    def save_context(self, session, percent):
        os.makedirs(self.kit("state"), exist_ok=True)
        with open(self.kit("state", session + ".context"), "w") as f:
            json.dump({"percent": percent, "saved_at": time.time()}, f)

    def test_handoff_hint_once_when_present(self):
        self.save_context("s9", 72)
        out = self.pretool(session="s9")
        self.assertIn("/handoff", out["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.pretool(session="s9"))

    def test_no_handoff_hint_while_away_or_below_line(self):
        self.save_context("s7", 40)
        self.assertIsNone(self.pretool(session="s7"))
        self.go_away()
        self.save_context("s8", 90)
        self.assertIsNone(self.pretool(session="s8"))

    def test_statusline_saves_context_per_session(self):
        self.run_cmd("statusline", stdin=json.dumps({"session_id": "abc", "context_window": {"used_percentage": 64}}))
        self.assertEqual(load(self.kit("state", "abc.context"))["percent"], 64)

    def test_window_that_already_reset_counts_as_zero(self):
        self.go_away()
        self.save_usage(week=99, resets_in=-60)
        self.assertIsNone(self.pretool())

    def test_five_hour_is_ignored_unless_configured(self):
        self.go_away()
        self.save_usage(week=10, five=99)
        self.assertIsNone(self.pretool())
        with open(self.kit("config.json"), "w") as f:
            json.dump({"five_hour_stop_percent": 95}, f)
        self.assertFalse(self.pretool(session="s2")["continue"])

    def test_run_env_counts_as_away(self):
        self.save_usage(week=92)
        out = self.pretool(env={"SLEEPOVER_AWAY": "1"})
        self.assertFalse(out["continue"])

    def test_away_expires(self):
        self.go_away()
        flag = os.path.join(self.project, ".claude", "sleepover", "on")
        with open(flag, "w") as f:
            json.dump({"started": time.time() - 20 * 3600}, f)
        self.save_usage(week=99)
        self.assertIsNone(self.pretool())

    def test_session_start_gives_rules_only_when_away(self):
        payload = json.dumps({"cwd": self.project, "source": "startup"})
        r = self.run_cmd("hook-session", stdin=payload)
        self.assertEqual(r.stdout.strip(), "")
        self.go_away()
        r = self.run_cmd("hook-session", stdin=payload)
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Rules while the person is away", ctx)

    def test_bad_input_never_breaks_a_session(self):
        r = self.run_cmd("hook-pretool", stdin="not json")
        self.assertEqual(r.returncode, 0)


class TestSync(Base):
    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_init_copies_setup_but_not_own_skills(self):
        self.write(os.path.join(self.claude, "CLAUDE.md"), "be brief")
        self.write(os.path.join(self.claude, "skills", "deploy", "SKILL.md"), "deploy skill")
        self.write(os.path.join(self.claude, "skills", "sleepover", "SKILL.md"), "machine path")
        self.write(os.path.join(self.claude, "skills", "sleepover", ".sleepover-installed"), "{}")
        self.write(os.path.join(self.claude, "skills", "handoff", "SKILL.md"), "my own handoff")
        self.write(os.path.join(self.claude, "settings.json"), "{}")
        shared = os.path.join(self.tmp, "shared")
        r = self.run_cmd("sync", "init", shared)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(os.path.join(shared, "CLAUDE.md")), "be brief")
        self.assertTrue(os.path.exists(os.path.join(shared, "skills", "deploy", "SKILL.md")))
        self.assertFalse(os.path.exists(os.path.join(shared, "skills", "sleepover")))
        self.assertEqual(read(os.path.join(shared, "skills", "handoff", "SKILL.md")), "my own handoff")
        self.assertFalse(os.path.exists(os.path.join(shared, "settings.json")))
        self.assertEqual(load(self.kit("config.json"))["sync_folder"], shared)

    def test_init_refuses_a_folder_with_files(self):
        shared = os.path.join(self.tmp, "full")
        self.write(os.path.join(shared, "notes.txt"), "x")
        r = self.run_cmd("sync", "init", shared)
        self.assertNotEqual(r.returncode, 0)

    def test_apply_adds_updates_with_backup_and_never_deletes(self):
        shared = os.path.join(self.tmp, "shared")
        self.write(os.path.join(shared, "CLAUDE.md"), "new rules")
        self.write(os.path.join(shared, "skills", "deploy", "SKILL.md"), "v2")
        self.write(os.path.join(shared, "skills", "handoff", "SKILL.md"), "should be skipped")
        self.write(os.path.join(self.claude, "skills", "handoff", "SKILL.md"), "installed by the kit")
        self.write(os.path.join(self.claude, "skills", "handoff", ".sleepover-installed"), "{}")
        self.write(os.path.join(self.claude, "CLAUDE.md"), "old rules")
        self.write(os.path.join(self.claude, "skills", "mine", "SKILL.md"), "keep me")
        self.write(os.path.join(self.claude, "settings.json"), '{"model": "x"}')
        dry = self.run_cmd("sync", shared, "--dry-run")
        self.assertIn("1 new, 1 updated", dry.stdout)
        self.assertEqual(read(os.path.join(self.claude, "CLAUDE.md")), "old rules")
        r = self.run_cmd("sync", shared)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(os.path.join(self.claude, "CLAUDE.md")), "new rules")
        self.assertEqual(read(os.path.join(self.claude, "skills", "deploy", "SKILL.md")), "v2")
        self.assertEqual(read(os.path.join(self.claude, "skills", "mine", "SKILL.md")), "keep me")
        self.assertEqual(read(os.path.join(self.claude, "skills", "handoff", "SKILL.md")), "installed by the kit")
        self.assertIn("skipped skills/handoff", r.stdout)
        self.assertEqual(read(os.path.join(self.claude, "settings.json")), '{"model": "x"}')
        backups = self.kit("sync-backups")
        stamp = os.listdir(backups)[0]
        self.assertEqual(read(os.path.join(backups, stamp, "CLAUDE.md")), "old rules")
        again = self.run_cmd("sync")
        self.assertIn("0 new, 0 updated", again.stdout)

    def test_dry_run_reports_changes_waiting_in_the_shared_repo(self):
        git = lambda *a, cwd=None: subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t"] + list(a),
                                                 cwd=cwd, capture_output=True, text=True, check=True)
        remote = os.path.join(self.tmp, "remote.git")
        git("init", "-q", "--bare", "-b", "main", remote)
        first = os.path.join(self.tmp, "first")
        git("clone", "-q", remote, first)
        self.write(os.path.join(first, "CLAUDE.md"), "v1")
        git("add", "-A", cwd=first)
        git("commit", "-qm", "v1", cwd=first)
        git("push", "-q", "origin", "HEAD:main", cwd=first)
        second = os.path.join(self.tmp, "second")
        git("clone", "-q", "-b", "main", remote, second)
        self.run_cmd("sync", second)
        self.write(os.path.join(first, "CLAUDE.md"), "v2")
        git("commit", "-qam", "v2", cwd=first)
        git("push", "-q", "origin", "HEAD:main", cwd=first)
        r = self.run_cmd("sync", "--dry-run")
        self.assertIn("1 change(s) waiting", r.stdout)
        self.assertIn("CLAUDE.md", r.stdout)
        self.assertEqual(read(os.path.join(self.claude, "CLAUDE.md")), "v1")
        self.run_cmd("sync")
        self.assertEqual(read(os.path.join(self.claude, "CLAUDE.md")), "v2")

    def test_uninstall_keeps_sync_backups_somewhere_visible(self):
        self.run_cmd("install", "--yes")
        shared = os.path.join(self.tmp, "shared")
        self.write(os.path.join(shared, "CLAUDE.md"), "shared rules")
        self.write(os.path.join(self.claude, "CLAUDE.md"), "this machine's only copy")
        self.run_cmd("sync", shared)
        r = self.run_cmd("uninstall")
        self.assertIn("sleepover-backups", r.stdout)
        root = os.path.join(self.home, "sleepover-backups")
        stamp = os.listdir(root)[0]
        found = []
        for dirpath, _dirs, files in os.walk(os.path.join(root, stamp)):
            found += [read(os.path.join(dirpath, f)) for f in files if f == "CLAUDE.md"]
        self.assertIn("this machine's only copy", found)

    def test_sync_on_start_runs_from_the_session_hook(self):
        shared = os.path.join(self.tmp, "shared")
        self.write(os.path.join(shared, "CLAUDE.md"), "from shared")
        os.makedirs(self.kit(), exist_ok=True)
        with open(self.kit("config.json"), "w") as f:
            json.dump({"sync_folder": shared, "sync_on_start": True}, f)
        self.run_cmd("hook-session", stdin=json.dumps({"cwd": self.project, "source": "startup"}))
        self.assertEqual(read(os.path.join(self.claude, "CLAUDE.md")), "from shared")


class TestProject(Base):
    def test_init_is_idempotent_and_keeps_claude_md(self):
        with open(os.path.join(self.project, "CLAUDE.md"), "w") as f:
            f.write("# My rules\n- tabs not spaces")
        self.run_cmd("init")
        self.run_cmd("init")
        text = read(os.path.join(self.project, "CLAUDE.md"))
        self.assertTrue(text.startswith("# My rules\n- tabs not spaces\n"))
        self.assertEqual(text.count("sleepover:start"), 1)
        self.assertTrue(os.path.exists(os.path.join(self.project, "DECISIONS.md")))
        self.assertTrue(os.path.exists(os.path.join(self.project, "NEEDS-YOU.md")))

    def test_on_off_from_a_subfolder(self):
        sub = os.path.join(self.project, "src", "deep")
        os.makedirs(sub)
        self.run_cmd("on", cwd=sub)
        self.assertTrue(os.path.exists(os.path.join(self.project, ".claude", "sleepover", "on")))
        self.assertEqual(read(os.path.join(self.project, ".claude", "sleepover", ".gitignore")), "*\n")
        r = self.run_cmd("status", cwd=sub)
        self.assertIn("away:      yes", r.stdout)
        self.run_cmd("off", cwd=sub)
        self.assertFalse(os.path.exists(os.path.join(self.project, ".claude", "sleepover", "on")))

    def test_run_passes_the_right_settings_to_claude(self):
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        fake = os.path.join(bindir, "claude")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nenv | grep -E '^(SLEEPOVER|CLAUDE_CODE_RETRY)' | sort\necho ARGS \"$@\"\n")
        os.chmod(fake, 0o755)
        r = self.run_cmd("run", "--reserve", "tests pass", env={"PATH": bindir + os.pathsep + "/usr/bin:/bin"})
        self.assertEqual(r.returncode, 0, r.stderr)
        logs = os.path.join(self.project, ".claude", "sleepover", "logs")
        out = read(os.path.join(logs, os.listdir(logs)[0]))
        self.assertIn("SLEEPOVER_AWAY=1", out)
        self.assertIn("SLEEPOVER_RESERVE=1", out)
        self.assertIn("CLAUDE_CODE_RETRY_WATCHDOG=1", out)
        self.assertIn("CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS=19800000", out)
        self.assertIn("ARGS -p /goal tests pass --permission-mode auto", out)


if __name__ == "__main__":
    unittest.main()
