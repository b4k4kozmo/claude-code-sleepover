# Sleepover for Claude Code

*By [b4k4kozmo](https://github.com/b4k4kozmo)*

**Leave Claude Code working overnight or while you're away, and come back to finished work, a short list of questions, and the weekly usage you meant to keep.**

If you've searched for any of these, this is for you:

- Claude Code stops overnight and waits for me to answer a question
- Claude Code hit the usage limit and didn't resume / continue after the 5-hour reset
- How do I run Claude Code unattended without burning my whole weekly limit?
- Claude forgets what we decided between sessions

You install it once. After that, in any project you type `/sleepover on` before you leave and `/sleepover off` when you're back.

## What it does

| Piece | What it fixes |
|---|---|
| **Safe mode** | Stops an unattended session when your **weekly** usage reaches a line you pick (90% by default), so a long run can't eat the reserve you wanted for tomorrow. It warns Claude at 85% so it can finish the step it's on and leave notes. One session you choose can be allowed to use the reserve. |
| **Parked questions** | While you're away, Claude can't stop and wait on a question. It writes the question to `NEEDS-YOU.md` with the option it went with and how to undo it, then keeps working. |
| **Overnight rules** | A short set of rules Claude gets whenever you're away, even after it compacts its memory: what "done" means, stay reversible (branches, no deploys, no messages, no spending), don't loop on a stuck problem, never weaken a test, leave a trail. |
| **Decisions log** | `DECISIONS.md`, where each settled choice gets an entry and a change names the entry it replaces. A short block in `CLAUDE.md` tells every session to read it before changing course, so old rules stop fighting new ones. |
| **Usage in your status line** | Shows `5h 23% · week 41%` at the bottom of Claude Code. If you already have a status line, yours keeps showing. |

## Why it's small

Claude Code already does a lot of this, and most people don't know it. Sleepover uses those features instead of rebuilding them:

- **Waiting out the 5-hour limit is built in.** In a terminal session signed in with a Claude plan, Claude Code waits for the reset and continues the task by itself (up to three times in a row). See [Wait for a usage limit to reset](https://code.claude.com/docs/en/interactive-mode.md#wait-for-a-usage-limit-to-reset). So there's no "daisy-chain" script here.
- **"Keep going until it's actually done" is built in.** That's [`/goal`](https://code.claude.com/docs/en/goal.md). Sleepover helps you write a good goal line and lets the goal do the looping.
- **Unattended scripts can wait out limits too.** `claude -p` runs don't get the automatic wait, but the [`CLAUDE_CODE_RETRY_WATCHDOG`](https://code.claude.com/docs/en/errors.md#tune-retry-behavior) settings make them wait. `sleepover run` sets them for you, with a cap so a run waits out a 5-hour limit but gives up on a weekly one that's days away.

What Claude Code doesn't do on its own is stop **before** a limit, park questions when nobody's there, or keep a decisions history. That's the part Sleepover adds.

## Install (once)

You need Claude Code (a recent version) and Python 3. Nothing else.

```
git clone https://github.com/b4k4kozmo/claude-code-sleepover
cd claude-code-sleepover
python3 sleepover.py install
```

On Windows use `py -3` or `python` in place of `python3`.

Before it changes anything, the installer lists exactly what it will write and asks you to confirm:

- `~/.claude/sleepover/`: the script, the rules, the templates and your settings
- `~/.claude/skills/sleepover/SKILL.md`: the `/sleepover` command. It only runs when you type it; Claude won't load it on its own.
- `~/.claude/settings.json`: two hooks and the status line are added. Your other settings and hooks stay, and a backup is saved next to it as `settings.json.before-sleepover`.

Run `python3 sleepover.py install --dry-run` to see the new settings without writing anything. Restart Claude Code afterward. You can delete the cloned folder once it's installed.

## Use it

### The easy way: leave a terminal open

1. In your project, type `/sleepover on`. The first time, it adds `NEEDS-YOU.md`, `DECISIONS.md` and a short block at the end of `CLAUDE.md`.
2. Press Shift+Tab until the mode reads **auto**, so tool calls don't wait for a click.
3. Start the work with a goal, for example:
   `/goal all tests in tests/ pass and NEEDS-YOU.md lists what's left, or stop after 40 turns`
4. Leave the terminal open and keep the computer awake (macOS: `caffeinate -i` in another tab; Windows: set sleep to Never while plugged in; Linux: your desktop's power settings).

When you're back, type `/sleepover off`. Claude summarizes `NEEDS-YOU.md`: questions first, then what's blocked, then what got done. Away mode also switches itself off after 16 hours in case you forget.

### For scripts: `sleepover run`

```
python3 ~/.claude/sleepover/sleepover.py run "the migration compiles and npm test exits 0"
```

This runs `claude -p "/goal ..." --permission-mode auto` in the current project with away mode on and the retry settings above, keeps a Mac awake while it runs, and writes the log to `.claude/sleepover/logs/`.

### Let one session use the reserve

Start that session with `SLEEPOVER_RESERVE=1`:

```
SLEEPOVER_RESERVE=1 claude                      # macOS / Linux
python3 ~/.claude/sleepover/sleepover.py run --reserve "..."
```

On Windows PowerShell: `$env:SLEEPOVER_RESERVE=1; claude`.

### Check where things stand

`/sleepover status` shows whether away mode is on, your last known usage, and your safe mode lines.

## Settings

Edit `~/.claude/sleepover/config.json`:

| Setting | Default | Meaning |
|---|---|---|
| `safe_mode` | `"away"` | `"away"`: only unattended sessions stop. `"always"`: every session. `"off"`: never. |
| `weekly_stop_percent` | `90` | Stop unattended work at this much weekly usage. |
| `weekly_warn_percent` | `85` | Tell Claude to wrap up its current step. |
| `five_hour_stop_percent` | `null` | Usually leave this off: Claude Code waits for the 5-hour reset anyway. Set it if you share a 5-hour window with other sessions and want headroom. |
| `away_hours` | `16` | Away mode turns itself off after this long. |
| `usage_max_age_minutes` | `180` | Usage numbers older than this count as unknown. |
| `run_max_usage_wait_hours` | `5.5` | How long `sleepover run` waits for a limit to reset before it gives up. |

## What it can't do

- **It can only see usage numbers your status line has seen.** Claude Code shares your 5-hour and weekly percentages only with the status line, and only on Pro, Max and Ultra plans, after the first reply of a session. Sleepover saves them each time the status line runs. A `claude -p` run doesn't update them, so in script-only setups safe mode works from the last terminal session's numbers and ignores them once they're 3 hours old. API-key and cloud-provider users don't get these numbers at all; there, set a budget with `--max-budget-usd` instead.
- **It stops on the next tool call, not mid-sentence.** A session that's thinking without using tools finishes its reply first.
- **It can't keep your computer awake or answer permission prompts.** Use auto mode and your system's sleep settings for that.
- **Auto mode isn't always available.** Some organizations turn it off, and it needs a recent model. Without it, unattended runs stop at the first permission prompt.
- **Cloud sessions and Cowork don't read `~/.claude`.** Sleepover is for Claude Code on your own computer.
- **Tested on Linux.** macOS and Windows (Git Bash) should work. Please open an issue if they don't.

## Uninstall

```
python3 ~/.claude/sleepover/sleepover.py uninstall
```

This removes the hooks, the `/sleepover` command and `~/.claude/sleepover/`, and puts your old status line back. `NEEDS-YOU.md`, `DECISIONS.md` and the block in `CLAUDE.md` stay in your projects; delete them if you don't want them.

## What's in here

| Path | What it is |
|---|---|
| `sleepover.py` | Everything: install, uninstall, the `/sleepover` switches, the status line, both hooks and `run`. Python standard library only. |
| `skill/SKILL.md` | The `/sleepover` command that gets installed. |
| `templates/RULES.md` | The overnight rules Claude gets while you're away. Edit the installed copy in `~/.claude/sleepover/` to make them yours. |
| `templates/NEEDS-YOU.md`, `templates/DECISIONS.md` | Starting files for each project. |
| `templates/CLAUDE-block.md` | The short block added to a project's `CLAUDE.md`. |
| `tests/` | Run `python3 -m unittest discover -s tests -v`. It works in a throwaway home folder, never your real settings. |

## How it works

- The **status line** gets your usage percentages from Claude Code, saves them to `~/.claude/sleepover/usage.json`, then draws the line (or runs your old status line command).
- A **PreToolUse hook** runs before each tool call. While you're away it turns questions into notes in `NEEDS-YOU.md`, and when the saved weekly number is past your line it ends the turn and writes why in `NEEDS-YOU.md`.
- A **SessionStart hook** gives Claude the overnight rules when a session starts, resumes or compacts while you're away.
- **Away mode** is a small file, `.claude/sleepover/on`, in the project. That folder has its own `.gitignore`, so it never gets committed. `sleepover run` sets away mode through an environment variable instead.

## License

MIT. Use it, change it, share it.
