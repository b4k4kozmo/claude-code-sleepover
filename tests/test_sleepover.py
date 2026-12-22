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
        skill = read(os.path.join(self.claude, "skills", "sleepover", "SKILL.md"))
        self.assertNotIn("{{SLEEPOVER}}", skill)
        self.assertIn("disable-model-invocation: true", skill)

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
        self.assertFalse(os.path.exists(os.path.join(self.claude, "skills", "sleepover")))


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

    def test_no_rate_limits_still_prints(self):
        r = self.run_cmd("statusline", stdin=json.dumps({"cwd": self.project}))
        self.assertEqual(r.returncode, 0)
        self.assertIn("week ?", r.stdout)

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
        self.save_usage(week=99, age=4 * 3600)
        self.assertIsNone(self.pretool())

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
        out = open(os.path.join(logs, os.listdir(logs)[0])).read()
        self.assertIn("SLEEPOVER_AWAY=1", out)
        self.assertIn("SLEEPOVER_RESERVE=1", out)
        self.assertIn("CLAUDE_CODE_RETRY_WATCHDOG=1", out)
        self.assertIn("CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS=19800000", out)
        self.assertIn("ARGS -p /goal tests pass --permission-mode auto", out)


if __name__ == "__main__":
    unittest.main()
