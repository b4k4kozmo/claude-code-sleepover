#!/usr/bin/env python3
"""Sleepover: let Claude Code work while you're away, and stop it before it
spends the part of your weekly usage you wanted to keep.

One file, standard library only. Subcommands:

  install            set it up once for your user (hooks, status line, /sleepover)
  uninstall          take it all back out and restore your old status line
  init               add DECISIONS.md, NEEDS-YOU.md and a short CLAUDE.md block here
  on | off | status  switch "away" mode for the project you're in
  run "<done when>"  start an unattended `claude -p` run that waits out 5-hour limits
  sync init <folder> start a shared config folder from this machine's ~/.claude
  sync [--dry-run]   pull that folder and copy it into ~/.claude (other machines)

Claude Code calls these itself once installed:

  statusline         saves your usage numbers, then draws the status line
  hook-pretool       parks questions and applies safe mode (PreToolUse)
  hook-session       hands Claude the overnight rules when away (SessionStart)

MIT License. https://github.com/b4k4kozmo/claude-code-sleepover
"""

import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import time

NAME = "sleepover"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.join(".claude", "sleepover")   # per project, ignored by git
BLOCK_START = "<!-- sleepover:start -->"
BLOCK_END = "<!-- sleepover:end -->"

DEFAULT_CONFIG = {
    # "away" = only unattended sessions stop, "always" = every session, "off" = never.
    "safe_mode": "away",
    "weekly_stop_percent": 90,
    "weekly_warn_percent": 85,
    # Leave at null: Claude Code already waits for the 5-hour reset and carries on.
    "five_hour_stop_percent": None,
    # Away mode switches itself off after this many hours, in case you forget.
    "away_hours": 16,
    # Usage numbers that haven't moved for this long count as unknown, and
    # safe mode does nothing on unknown numbers.
    "usage_max_age_minutes": 30,
    # Once a conversation is this full, Claude is told once to hand off to a
    # fresh session at the next safe point. null turns the hint off.
    "handoff_hint_percent": 60,
    # Shared config folder for several machines (set by `sync init` or `sync <folder>`).
    "sync_folder": None,
    # Pull and apply the shared config each time a session starts.
    "sync_on_start": False,
    # How long `run` lets a request wait for a limit to reset (5.5 h = wait out
    # the 5-hour window, give up on a weekly limit that is days away).
    "run_max_usage_wait_hours": 5.5,
    # Your previous status line command, if you had one. Sleepover runs it for you.
    "chain_statusline": None,
    # With your own status line, also show the usage numbers on a line under it.
    "statusline_append_usage": False,
}


# ---------------------------------------------------------------- paths

def claude_home():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def kit_home():
    return os.path.join(claude_home(), NAME)


def config_path():
    return os.path.join(kit_home(), "config.json")


def usage_path():
    return os.path.join(kit_home(), "usage.json")


def state_dir():
    return os.path.join(kit_home(), "state")


def now():
    return time.time()


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(read_json(config_path(), {}) or {})
    return cfg


def read_stdin_json():
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}, raw
    except ValueError:
        return {}, ""


# ---------------------------------------------------------------- project + away

def find_project(start=None):
    """Nearest folder at or above `start` holding .claude/ or .git, else `start`."""
    start = os.path.abspath(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    cur = start
    while True:
        if os.path.isfile(os.path.join(cur, PROJECT_DIR, "on")):
            return cur
        if os.path.isdir(os.path.join(cur, ".git")) or os.path.isdir(os.path.join(cur, ".claude")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return start
        cur = parent


def project_state(project):
    """<project>/.claude/sleepover/, with a .gitignore so none of it gets committed."""
    path = os.path.join(project, PROJECT_DIR)
    os.makedirs(path, exist_ok=True)
    ignore = os.path.join(path, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w", encoding="utf-8") as f:
            f.write("*\n")
    return path


def flag_path(project):
    return os.path.join(project, PROJECT_DIR, "on")


def away_info(project, cfg):
    """Returns (is_away, why)."""
    if os.environ.get("SLEEPOVER_AWAY") == "1":
        return True, "started by `sleepover run`"
    data = read_json(flag_path(project))
    if not data:
        return False, "off"
    started = data.get("started", 0)
    if now() - started > float(cfg["away_hours"]) * 3600:
        return False, "expired"
    return True, "switched on at " + _dt.datetime.fromtimestamp(started).strftime("%a %H:%M")


def is_reserve():
    return os.environ.get("SLEEPOVER_RESERVE") == "1"


# ---------------------------------------------------------------- usage

def current_usage(cfg):
    """{'five_hour': pct or None, 'seven_day': pct or None, 'age_min': float or None}"""
    data = read_json(usage_path())
    out = {"five_hour": None, "seven_day": None, "age_min": None}
    if not data:
        return out
    age = (now() - data.get("saved_at", 0)) / 60.0
    out["age_min"] = age
    if age > float(cfg["usage_max_age_minutes"]):
        return out
    for key in ("five_hour", "seven_day"):
        win = data.get(key) or {}
        pct = win.get("used_percentage")
        resets = win.get("resets_at")
        if pct is None:
            continue
        if resets and resets <= now():
            pct = 0.0  # window rolled over since we saved it
        out[key] = float(pct)
    return out


def fmt_pct(p):
    return "?" if p is None else "%d%%" % round(p)


# ---------------------------------------------------------------- statusline

def cmd_statusline():
    data, raw = read_stdin_json()
    rl = data.get("rate_limits") or {}
    saved = {}
    for key in ("five_hour", "seven_day"):
        win = rl.get(key)
        if isinstance(win, dict) and win.get("used_percentage") is not None:
            saved[key] = {"used_percentage": win.get("used_percentage"), "resets_at": win.get("resets_at")}
    if saved:
        old = read_json(usage_path(), {}) or {}
        changed = any(old.get(k) != v for k, v in saved.items())
        # saved_at is when the numbers last moved. A status line that redraws
        # on a timer re-sends the same old numbers, and that must not make
        # them look fresh.
        if changed or "saved_at" not in old:
            old.update(saved)
            old["saved_at"] = now()
            try:
                write_json(usage_path(), old)
            except OSError:
                pass
    ctx = (data.get("context_window") or {}).get("used_percentage")
    if ctx is not None and data.get("session_id"):
        try:
            write_json(os.path.join(state_dir(), data["session_id"] + ".context"),
                       {"percent": ctx, "saved_at": now()})
        except OSError:
            pass

    cfg = load_config()
    chain = cfg.get("chain_statusline")
    u = current_usage(cfg)
    if chain:
        try:
            res = subprocess.run(chain, shell=True, input=raw, capture_output=True, text=True, timeout=10)
            sys.stdout.write(res.stdout)
            if cfg.get("statusline_append_usage"):
                if res.stdout and not res.stdout.endswith("\n"):
                    sys.stdout.write("\n")
                print("5h %s · week %s" % (fmt_pct(u["five_hour"]), fmt_pct(u["seven_day"])))
            return 0
        except (OSError, subprocess.SubprocessError):
            pass
    parts = ["5h " + fmt_pct(u["five_hour"]), "week " + fmt_pct(u["seven_day"])]
    project = find_project(data.get("workspace", {}).get("project_dir") or data.get("cwd"))
    if away_info(project, cfg)[0]:
        parts.append("sleepover on")
    print(" · ".join(parts))
    return 0


# ---------------------------------------------------------------- hooks

def once_per_session(session_id, label):
    """True the first time it's called for this session and label."""
    if not session_id:
        return True
    path = os.path.join(state_dir(), "%s.%s" % (session_id, label))
    if os.path.exists(path):
        return False
    try:
        os.makedirs(state_dir(), exist_ok=True)
        open(path, "w").close()
    except OSError:
        pass
    return True


def note_in_needs_you(project, line):
    path = os.path.join(project, "NEEDS-YOU.md")
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        marker = "## Blocked"
        entry = "- " + line + "\n"
        if marker in text:
            text = text.replace(marker + "\n", marker + "\n" + entry, 1)
        else:
            text += "\n" + marker + "\n" + entry
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


def emit(obj):
    print(json.dumps(obj))
    return 0


def cmd_hook_pretool():
    data, _ = read_stdin_json()
    cfg = load_config()
    project = find_project(data.get("cwd"))
    away, _why = away_info(project, cfg)
    tool = data.get("tool_name", "")
    session = data.get("session_id", "")

    # 1. Nobody is there to answer: park the question instead of waiting all night.
    if away and tool == "AskUserQuestion":
        return emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "The person is away (sleepover is on), so this question would wait until morning. "
                "Add it to NEEDS-YOU.md under Questions with the options, the one you are going "
                "with and why, and how to undo it. Then carry on: take the safe, reversible option, "
                "or skip that piece and work on something that doesn't depend on the answer."),
        }})

    # 2. Safe mode: keep the reserve you asked for. It acts only on fresh numbers.
    mode = cfg.get("safe_mode", "away")
    if not (mode == "off" or (mode == "away" and not away) or is_reserve()):
        out = safe_mode_check(cfg, project, session)
        if out:
            return emit(out)

    # 3. A long conversation re-reads itself on every step: suggest a fresh session.
    hint_at = cfg.get("handoff_hint_percent")
    ctx = read_json(os.path.join(state_dir(), session + ".context")) if session else None
    # Not while away: nobody would be there to start the fresh session.
    if hint_at is not None and not away and ctx and now() - ctx.get("saved_at", 0) < 1800 \
            and float(ctx.get("percent") or 0) >= float(hint_at) and once_per_session(session, "handoff"):
        return emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": (
                "This conversation is %d%% full, so every step now re-reads a lot of history. "
                "Unless the job is nearly done, mention once to the person that at the next safe "
                "point they can type /%s to continue in a fresh session, which is cheaper."
                % (round(float(ctx["percent"])), command_names(cfg)["handoff"])),
        }})

    return 0


def safe_mode_check(cfg, project, session):
    u = current_usage(cfg)
    week, five = u["seven_day"], u["five_hour"]
    stop_w = cfg.get("weekly_stop_percent")
    warn_w = cfg.get("weekly_warn_percent")
    stop_5 = cfg.get("five_hour_stop_percent")

    hit = None
    if week is not None and stop_w is not None and week >= float(stop_w):
        hit = "weekly usage is at %s (safe mode stops at %s%%)" % (fmt_pct(week), stop_w)
    elif five is not None and stop_5 is not None and five >= float(stop_5):
        hit = "5-hour usage is at %s (safe mode stops at %s%%)" % (fmt_pct(five), stop_5)
    if hit:
        if once_per_session(session, "stopped"):
            stamp = _dt.datetime.now().strftime("%a %H:%M")
            note_in_needs_you(project, "%s: sleepover stopped this session because %s. "
                              "Start it with SLEEPOVER_RESERVE=1 to use the reserve." % (stamp, hit))
        return {
            "continue": False,
            "stopReason": "Sleepover safe mode: " + hit + ".",
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "Sleepover safe mode: " + hit + ".",
            },
        }

    if week is not None and warn_w is not None and week >= float(warn_w):
        if once_per_session(session, "warned"):
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": (
                    "Weekly usage is at %s. Sleepover will stop this session at %s%%. "
                    "Finish the step you are on, update Done and Still to do in NEEDS-YOU.md, "
                    "and commit, so the next run can pick up cleanly." % (fmt_pct(week), stop_w)),
            }}
    return None


def rules_text():
    for base in (kit_home(), os.path.join(HERE, "templates"), HERE):
        path = os.path.join(base, "RULES.md")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    return ""


def cmd_hook_session():
    data, _ = read_stdin_json()
    cfg = load_config()
    if cfg.get("sync_on_start") and cfg.get("sync_folder") and data.get("source") == "startup":
        try:
            sync_apply(cfg["sync_folder"], quiet=True)
        except Exception:
            pass
    project = find_project(data.get("cwd"))
    away, why = away_info(project, cfg)
    if not away:
        return 0
    u = current_usage(cfg)
    head = ("Sleepover is on for this project (%s). The person is away. "
            "Last known usage: 5-hour %s, weekly %s." % (why, fmt_pct(u["five_hour"]), fmt_pct(u["seven_day"])))
    if is_reserve():
        head += " This session may use the reserve, so safe mode won't stop it."
    return emit({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": head + "\n\n" + rules_text(),
    }})


# ---------------------------------------------------------------- project commands

def template(name):
    for base in (os.path.join(kit_home(), "templates"), os.path.join(HERE, "templates")):
        path = os.path.join(base, name)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    raise SystemExit("sleepover: template %s not found; run install again" % name)


def cmd_init(project=None, quiet=False):
    project = project or find_project()
    made = []
    for name in ("NEEDS-YOU.md", "DECISIONS.md"):
        path = os.path.join(project, name)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(template(name))
            made.append(name)
    claude_md = os.path.join(project, "CLAUDE.md")
    existing = ""
    if os.path.exists(claude_md):
        with open(claude_md, "r", encoding="utf-8") as f:
            existing = f.read()
    if BLOCK_START not in existing:
        block = template("CLAUDE-block.md").strip() + "\n"
        with open(claude_md, "a", encoding="utf-8") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write(("\n" if existing else "") + BLOCK_START + "\n" + block + BLOCK_END + "\n")
        made.append("CLAUDE.md block")
    if not quiet:
        print("sleepover: " + (("added " + ", ".join(made)) if made else "already set up") + " in " + project)
    return 0


def cmd_on():
    project = find_project()
    cmd_init(project, quiet=True)
    project_state(project)
    write_json(flag_path(project), {"started": now()})
    cfg = load_config()
    u = current_usage(cfg)
    print("sleepover: on for %s (switches off by itself after %s h)." % (project, cfg["away_hours"]))
    print("usage now: 5-hour %s, weekly %s%s" % (fmt_pct(u["five_hour"]), fmt_pct(u["seven_day"]),
          "" if u["seven_day"] is not None else " (unknown until the status line has run once)"))
    return 0


def cmd_off():
    project = find_project()
    try:
        os.remove(flag_path(project))
    except OSError:
        pass
    print("sleepover: off for " + project)
    return 0


def cmd_status():
    project = find_project()
    cfg = load_config()
    away, why = away_info(project, cfg)
    u = current_usage(cfg)
    age = "never saved" if u["age_min"] is None else "%d min old" % u["age_min"]
    print("project:   " + project)
    print("away:      %s (%s)" % ("yes" if away else "no", why))
    print("usage:     5-hour %s, weekly %s (%s)" % (fmt_pct(u["five_hour"]), fmt_pct(u["seven_day"]), age))
    print("safe mode: %s, warn at %s%%, stop at %s%% weekly%s" % (
        cfg["safe_mode"], cfg["weekly_warn_percent"], cfg["weekly_stop_percent"],
        "" if cfg["five_hour_stop_percent"] is None else ", %s%% 5-hour" % cfg["five_hour_stop_percent"]))
    print("reserve:   " + ("this shell (SLEEPOVER_RESERVE=1)" if is_reserve() else "no"))
    return 0


def cmd_run(args):
    reserve = "--reserve" in args
    args = [a for a in args if a != "--reserve"]
    if not args:
        raise SystemExit('usage: sleepover run [--reserve] "what done looks like"')
    condition = " ".join(args)
    claude = shutil.which("claude")
    if not claude:
        raise SystemExit("sleepover: can't find the `claude` command on PATH")
    cfg = load_config()
    project = find_project()
    cmd_init(project, quiet=True)
    env = dict(os.environ)
    env["SLEEPOVER_AWAY"] = "1"
    if reserve:
        env["SLEEPOVER_RESERVE"] = "1"
    env["CLAUDE_CODE_RETRY_WATCHDOG"] = "1"
    env["CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS"] = str(int(float(cfg["run_max_usage_wait_hours"]) * 3600 * 1000))
    log_dir = os.path.join(project_state(project), "logs")
    os.makedirs(log_dir, exist_ok=True)
    log = os.path.join(log_dir, _dt.datetime.now().strftime("%Y-%m-%d-%H%M") + ".jsonl")
    argv = [claude, "-p", "/goal " + condition, "--permission-mode", "auto",
            "--output-format", "stream-json", "--verbose"]
    if shutil.which("caffeinate"):  # macOS: keep the machine awake while this runs
        argv = ["caffeinate", "-i"] + argv
    print("sleepover: running in %s\nlog: %s" % (project, log))
    with open(log, "w", encoding="utf-8") as out:
        return subprocess.call(argv, cwd=project, env=env, stdout=out, stderr=subprocess.STDOUT)


# ---------------------------------------------------------------- sync (several machines)

OWN_SKILLS = ("sleepover", "handoff", "devices")   # installed per machine, never synced
OUR_MARKER = ".sleepover-installed"
SYNC_DIRS = ("skills", "agents", "commands")
SYNC_README = """# Shared Claude Code setup

This folder holds the Claude Code setup you want on every machine: CLAUDE.md
and your skills, agents and commands. Keep it in a PRIVATE git repository.

- Change things here, commit and push.
- On each machine: `sleepover.py sync` pulls and copies this into ~/.claude.
- settings.json, sign-ins and history stay per machine and never come here.
"""


def sync_items(folder):
    """(relative path, is_dir) for everything sync manages in `folder`."""
    items = []
    if os.path.isfile(os.path.join(folder, "CLAUDE.md")):
        items.append(("CLAUDE.md", False))
    for d in SYNC_DIRS:
        base = os.path.join(folder, d)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if name.startswith("."):
                continue
            if d == "skills" and os.path.isfile(os.path.join(base, name, OUR_MARKER)):
                continue  # this kit's own commands hold paths for one machine
            items.append((d + "/" + name, os.path.isdir(os.path.join(base, name))))
    return items


def files_under(path):
    if os.path.isfile(path):
        return [""]
    out = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in files:
            out.append(os.path.relpath(os.path.join(root, f), path))
    return sorted(out)


def same_file(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def sync_init(folder):
    folder = os.path.abspath(os.path.expanduser(folder))
    if os.path.isdir(folder) and os.listdir(folder):
        if os.path.isdir(os.path.join(folder, ".git")):
            cfg = load_config()
            cfg["sync_folder"] = folder
            write_json(config_path(), cfg)
            print("sleepover: %s already has files; using it as your shared folder. Run: sleepover.py sync" % folder)
            return 0
        raise SystemExit("sleepover: %s isn't empty. Pick a new folder." % folder)
    os.makedirs(folder, exist_ok=True)
    src = claude_home()
    copied = []
    for rel, _is_dir in sync_items(src):
        a, b = os.path.join(src, rel), os.path.join(folder, rel)
        if os.path.isdir(a):
            shutil.copytree(a, b, ignore=shutil.ignore_patterns(".*"))
        else:
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(a, b)
        copied.append(rel)
    with open(os.path.join(folder, "README.md"), "w", encoding="utf-8") as f:
        f.write(SYNC_README)
    with open(os.path.join(folder, ".gitignore"), "w", encoding="utf-8") as f:
        f.write(".DS_Store\n*.tmp\n")
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q", folder], check=False)
    cfg = load_config()
    cfg["sync_folder"] = folder
    write_json(config_path(), cfg)
    print("sleepover: shared folder ready at " + folder)
    print("  copied: " + (", ".join(copied) if copied else "nothing yet (no CLAUDE.md or skills found)"))
    print("Next: commit it and push it to a PRIVATE repository, then on each other machine")
    print("clone it and run: sleepover.py sync <that folder>")
    return 0


def sync_apply(folder, dry_run=False, quiet=False):
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        raise SystemExit("sleepover: shared folder %s not found" % folder)
    say = (lambda *a: None) if quiet else print
    is_git = os.path.isdir(os.path.join(folder, ".git")) and shutil.which("git")
    has_remote = is_git and subprocess.run(["git", "-C", folder, "remote"], capture_output=True, text=True).stdout.strip()
    if has_remote and dry_run:
        try:
            subprocess.run(["git", "-C", folder, "fetch", "-q"], capture_output=True, text=True, timeout=30)
            waiting = subprocess.run(["git", "-C", folder, "rev-list", "--count", "HEAD..@{u}"],
                                     capture_output=True, text=True).stdout.strip()
            if waiting and waiting != "0":
                files = subprocess.run(["git", "-C", folder, "diff", "--name-only", "HEAD", "@{u}"],
                                       capture_output=True, text=True).stdout.split()
                say("sleepover: %s change(s) waiting in the shared repository (%s). Run sync to get them."
                    % (waiting, ", ".join(files) or "no file changes"))
            elif waiting == "0":
                say("sleepover: the shared folder has everything from the shared repository.")
        except subprocess.TimeoutExpired:
            say("sleepover: couldn't reach the shared repository to check for changes.")
    if has_remote and not dry_run:
        try:
            r = subprocess.run(["git", "-C", folder, "pull", "--ff-only", "-q"],
                               capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                lines = r.stderr.strip().splitlines() or ["unknown error"]
                say("sleepover: couldn't pull (%s); using the copy you have." % lines[-1])
        except subprocess.TimeoutExpired:
            say("sleepover: pull took too long; using the copy you have.")
    dest_root = claude_home()
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_root = os.path.join(kit_home(), "sync-backups", stamp)
    new, updated, kept = [], [], 0
    skipped = []
    for rel, _is_dir in sync_items(folder):
        src = os.path.join(folder, rel)
        if rel.startswith("skills/") and os.path.isfile(os.path.join(dest_root, rel, OUR_MARKER)):
            skipped.append(rel)
            continue
        for sub in files_under(src):
            a = os.path.join(src, sub) if sub else src
            relfile = os.path.join(rel, sub) if sub else rel
            b = os.path.join(dest_root, relfile)
            if os.path.exists(b):
                if same_file(a, b):
                    kept += 1
                    continue
                updated.append(relfile)
                if not dry_run:
                    os.makedirs(os.path.dirname(os.path.join(backup_root, relfile)), exist_ok=True)
                    shutil.copy2(b, os.path.join(backup_root, relfile))
            else:
                new.append(relfile)
            if not dry_run:
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(a, b)
    verb = "would change" if dry_run else "changed"
    say("sleepover sync (%s): %d new, %d updated, %d already the same." % (verb, len(new), len(updated), kept))
    for x in new:
        say("  + " + x)
    for x in updated:
        say("  ~ " + x)
    for x in skipped:
        say("  skipped %s: a Sleepover command uses that name here. Run the install again and it moves aside." % x)
    if updated and not dry_run:
        say("  your old copies of updated files are in " + backup_root)
    return 0


def cmd_sync(args):
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    if args[:1] == ["init"]:
        if len(args) < 2:
            raise SystemExit("usage: sleepover sync init <new folder>")
        return sync_init(args[1])
    cfg = load_config()
    if args:
        folder = os.path.abspath(os.path.expanduser(args[0]))
        if not dry:
            cfg["sync_folder"] = folder
            write_json(config_path(), cfg)
    else:
        folder = cfg.get("sync_folder")
        if not folder:
            raise SystemExit("usage: sleepover sync <shared folder>   (or `sync init <folder>` on your first machine)")
    return sync_apply(folder, dry_run=dry)


# ---------------------------------------------------------------- install

def py_cmd():
    return sys.executable.replace("\\", "/")


def our_hook(sub):
    return {"type": "command", "command": py_cmd(),
            "args": [os.path.join(kit_home(), "sleepover.py").replace("\\", "/"), sub]}


def is_ours(handler):
    blob = json.dumps(handler)
    return "sleepover.py" in blob


def strip_ours(settings):
    hooks = settings.get("hooks") or {}
    for event in list(hooks):
        groups = []
        for g in hooks[event]:
            kept = [h for h in g.get("hooks", []) if not is_ours(h)]
            if kept:
                g = dict(g)
                g["hooks"] = kept
                groups.append(g)
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    if "hooks" in settings and not settings["hooks"]:
        del settings["hooks"]
    return settings


def statusline_command():
    script = os.path.join(kit_home(), "sleepover.py").replace("\\", "/")
    return '"%s" "%s" statusline' % (py_cmd(), script)


SKILL_MARKER = ".sleepover-installed"


def file_hash(path):
    import hashlib
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def is_our_skill_dir(path):
    return os.path.isfile(os.path.join(path, SKILL_MARKER))


def is_older_install(path):
    """A command from a Sleepover version before the marker file: it names this kit's script."""
    try:
        with open(os.path.join(path, "SKILL.md"), "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False
    script = os.path.join(kit_home(), "sleepover.py").replace("\\", "/")
    return script in text and set(os.listdir(path)) == {"SKILL.md"}


def plan_skills(skills_root):
    """{base name: folder name}. Never takes a folder that holds someone else's skill."""
    plan, skipped = {}, []
    for base in OWN_SKILLS:
        options = [base, "sleepover-" + base] if base != "sleepover" else ["sleepover", "sleepover-kit"]
        for name in options:
            path = os.path.join(skills_root, name)
            if not os.path.exists(path) or is_our_skill_dir(path) or is_older_install(path):
                plan[base] = name
                break
        else:
            skipped.append(base)
    return plan, skipped


def command_names(cfg=None):
    cfg = cfg or load_config()
    names = dict((b, b) for b in OWN_SKILLS)
    names.update(cfg.get("installed_skills") or {})
    return names


def fill_skill(text, run_line, names):
    text = text.replace("{{SLEEPOVER}}", run_line)
    for base, name in names.items():
        text = text.replace("{{CMD:%s}}" % base, name)
    return text


def backups_home():
    """A folder people can find, outside the hidden ~/.claude."""
    stamp = _dt.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    return os.path.join(os.path.expanduser("~"), "sleepover-backups", stamp)


def cmd_install(dry_run=False, assume_yes=False, auto_mode=False):
    home = kit_home()
    settings_file = os.path.join(claude_home(), "settings.json")
    settings = {}
    if os.path.exists(settings_file):
        try:
            with open(settings_file, "r", encoding="utf-8") as f:
                settings = json.load(f)
        except ValueError:
            raise SystemExit("sleepover: %s isn't valid JSON; fix it first. Nothing was changed." % settings_file)
    cfg = load_config()
    first_install = not os.path.exists(config_path())
    if first_install:
        cfg["settings_existed"] = os.path.exists(settings_file)

    old_sl_obj = settings.get("statusLine")
    if old_sl_obj and "sleepover.py" not in (old_sl_obj.get("command") or ""):
        cfg["chain_statusline"] = old_sl_obj.get("command")
        cfg["statusline_was"] = old_sl_obj
    elif first_install:
        cfg["statusline_was"] = None

    new = strip_ours(json.loads(json.dumps(settings)))
    hooks = new.setdefault("hooks", {})
    hooks.setdefault("PreToolUse", []).append({"hooks": [our_hook("hook-pretool")]})
    hooks.setdefault("SessionStart", []).append({"matcher": "startup|resume|compact",
                                                  "hooks": [our_hook("hook-session")]})
    sl = {"type": "command", "command": statusline_command(), "refreshInterval": 60}
    was = cfg.get("statusline_was") or {}
    for key in ("padding", "hideVimModeIndicator", "refreshInterval"):
        if key in was:
            sl[key] = was[key]
    new["statusLine"] = sl
    old_mode = (settings.get("permissions") or {}).get("defaultMode")
    if auto_mode and old_mode != "auto":
        new.setdefault("permissions", {})["defaultMode"] = "auto"
        if "auto_mode_was" not in cfg:
            cfg["auto_mode_was"] = old_mode

    skills_root = os.path.join(claude_home(), "skills")
    plan, skipped = plan_skills(skills_root)
    about = {"sleepover": "on | off | status (only when you type it)",
             "handoff": "write HANDOFF.md for a fresh session",
             "devices": "set up Claude Code on more machines (only when you type it)"}
    print("sleepover will write these files (nothing outside them):")
    print("  " + home + "/   this script, the rules and the templates, your settings")
    for base, name in plan.items():
        note = "" if name == base else "   (you already have a /%s skill, so this one is /%s)" % (base, name)
        print("  %s/%s/   /%s: %s%s" % (skills_root, name, name, about[base], note))
    for base in skipped:
        print("  (skipping /%s: you already have skills with that name and the backup name)" % base)
    print("  " + settings_file + "   adds 2 hooks and the status line; a backup is kept")
    if auto_mode and old_mode != "auto":
        print("  ...and sets permissions.defaultMode to \"auto\" in that file (was %s)" % (old_mode or "not set"))
    print("Your own skills and files are never overwritten. Undo it all with: sleepover.py uninstall")
    if dry_run:
        print("\nsettings.json would become:")
        print(json.dumps(new, indent=2))
        return 0
    if not assume_yes:
        try:
            answer = input("Go ahead? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print("sleepover: nothing was changed.")
            return 1

    os.makedirs(os.path.join(home, "templates"), exist_ok=True)
    shutil.copy2(os.path.abspath(__file__), os.path.join(home, "sleepover.py"))
    src_t = os.path.join(HERE, "templates")
    for name in os.listdir(src_t):
        shutil.copy2(os.path.join(src_t, name), os.path.join(home, "templates", name))
    shutil.copy2(os.path.join(src_t, "RULES.md"), os.path.join(home, "RULES.md"))

    # Folders a previous install made under a different name go first.
    for base, name in (cfg.get("installed_skills") or {}).items():
        old = os.path.join(skills_root, name)
        if plan.get(base) != name and is_our_skill_dir(old):
            remove_our_skill(old, None)
    names = dict((b, b) for b in OWN_SKILLS)
    names.update(plan)
    run_line = '"%s" "%s"' % (py_cmd(), os.path.join(home, "sleepover.py").replace("\\", "/"))
    for base, name in plan.items():
        skill_dir = os.path.join(skills_root, name)
        os.makedirs(skill_dir, exist_ok=True)
        with open(os.path.join(HERE, "skills", base, "SKILL.md"), "r", encoding="utf-8") as f:
            skill = fill_skill(f.read(), run_line, names)
        with open(os.path.join(skill_dir, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(skill)
        with open(os.path.join(skill_dir, SKILL_MARKER), "w", encoding="utf-8") as f:
            json.dump({"sha256": file_hash(os.path.join(skill_dir, "SKILL.md"))}, f)
    cfg["installed_skills"] = plan
    write_json(config_path(), cfg)

    if os.path.exists(settings_file):
        backup = settings_file + ".before-sleepover"
        if not os.path.exists(backup):
            shutil.copy2(settings_file, backup)
    write_json(settings_file, new)
    print("sleepover: installed.")
    print("  hooks + status line -> " + settings_file)
    print("  commands -> " + ", ".join("/" + n for n in plan.values()))
    print("  settings -> " + config_path())
    if cfg.get("chain_statusline"):
        print("  your own status line still shows. To add the usage numbers under it, set")
        print('  "statusline_append_usage": true in ' + config_path())
    print("Restart Claude Code, then in a project type: /%s on" % names["sleepover"])
    return 0


def remove_our_skill(path, backup_dir):
    """Delete a skill folder this kit wrote. If someone edited it, move it to backup_dir instead."""
    marker = read_json(os.path.join(path, SKILL_MARKER), {}) or {}
    untouched = marker.get("sha256") and marker.get("sha256") == file_hash(os.path.join(path, "SKILL.md"))
    extra = [f for f in os.listdir(path) if f not in ("SKILL.md", SKILL_MARKER)]
    if untouched and not extra:
        shutil.rmtree(path, ignore_errors=True)
        return None
    if backup_dir is None:
        return None
    dest = os.path.join(backup_dir, "skills", os.path.basename(path))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(path, dest)
    return dest


def cmd_uninstall():
    settings_file = os.path.join(claude_home(), "settings.json")
    settings = read_json(settings_file, {}) or {}
    cfg = load_config()
    backup_dir = backups_home()
    kept = []

    strip_ours(settings)
    sl = settings.get("statusLine") or {}
    if "sleepover.py" in (sl.get("command") or ""):
        if cfg.get("statusline_was"):
            settings["statusLine"] = cfg["statusline_was"]
        elif cfg.get("chain_statusline"):
            settings["statusLine"] = {"type": "command", "command": cfg["chain_statusline"]}
        else:
            del settings["statusLine"]
    if "auto_mode_was" in cfg and (settings.get("permissions") or {}).get("defaultMode") == "auto":
        if cfg["auto_mode_was"] is None:
            del settings["permissions"]["defaultMode"]
            if not settings["permissions"]:
                del settings["permissions"]
        else:
            settings["permissions"]["defaultMode"] = cfg["auto_mode_was"]
    if os.path.exists(settings_file):
        if not settings and cfg.get("settings_existed") is False:
            os.remove(settings_file)
        else:
            write_json(settings_file, settings)

    skills_root = os.path.join(claude_home(), "skills")
    names = set((cfg.get("installed_skills") or {}).values())
    names.update(n for b in OWN_SKILLS for n in (b, "sleepover-" + b, "sleepover-kit"))
    for name in sorted(names):
        path = os.path.join(skills_root, name)
        if is_our_skill_dir(path):
            moved = remove_our_skill(path, backup_dir)
            if moved:
                kept.append("your edited /%s skill" % name)

    def keep(src, label):
        if os.path.exists(src):
            os.makedirs(backup_dir, exist_ok=True)
            shutil.move(src, os.path.join(backup_dir, os.path.basename(src)))
            kept.append(label)
    keep(os.path.join(kit_home(), "sync-backups"), "files sync replaced")
    keep(settings_file + ".before-sleepover", "settings.json from before the install")
    shutil.rmtree(kit_home(), ignore_errors=True)

    print("sleepover: removed. Project files (NEEDS-YOU.md, DECISIONS.md, the CLAUDE.md block) are yours to keep.")
    if kept:
        print("  kept in %s: %s" % (backup_dir, ", ".join(kept)))
    return 0


# ---------------------------------------------------------------- main

def main(argv):
    if not argv:
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    table = {
        "statusline": cmd_statusline,
        "hook-pretool": cmd_hook_pretool,
        "hook-session": cmd_hook_session,
        "init": lambda: cmd_init(),
        "on": cmd_on,
        "off": cmd_off,
        "status": cmd_status,
        "uninstall": cmd_uninstall,
        "install": lambda: cmd_install(dry_run="--dry-run" in rest, assume_yes="--yes" in rest,
                                       auto_mode="--auto-mode" in rest),
        "sync": lambda: cmd_sync(rest),
        "run": lambda: cmd_run(rest),
    }
    if cmd not in table:
        print(__doc__)
        return 2
    try:
        return table[cmd]() or 0
    except SystemExit:
        raise
    except Exception as exc:  # a hook must never break the session
        if cmd.startswith("hook-") or cmd == "statusline":
            sys.stderr.write("sleepover: %s\n" % exc)
            return 0
        raise


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
