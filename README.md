# Sleepover for Claude Code

*By [b4k4kozmo](https://github.com/b4k4kozmo)*

**Leave Claude Code working overnight or while you're away, across one machine or several, and come back to finished work, a short list of questions, and the weekly usage you meant to keep.**

If you've searched for any of these, this is for you:

- Claude Code stops overnight and waits for me to answer a question
- Claude Code hit the usage limit and didn't resume / continue after the 5-hour reset
- How do I run Claude Code unattended without burning my whole weekly limit?
- Claude forgets what we decided between sessions
- Long Claude Code sessions get slow and eat my limits
- How do I run Claude Code on several computers with the same skills and settings?
- Remote Control sessions keep asking me to approve every step

You install it once per machine. After that, in any project you type `/sleepover on` before you leave and `/sleepover off` when you're back.

## What it does

| Piece | What it fixes |
|---|---|
| **Safe mode** | Stops an unattended session when your **weekly** usage reaches a line you pick (90% by default), so a long run can't eat the reserve you wanted for tomorrow. It warns Claude at 85% so it can finish the step it's on and leave notes. One session you choose can be allowed to use the reserve. |
| **Parked questions** | While you're away, Claude can't stop and wait on a question. It writes the question to `NEEDS-YOU.md` with the option it went with and how to undo it, then keeps working. |
| **Overnight rules** | A short set of rules Claude gets whenever you're away, even after it compacts its memory: what "done" means, stay reversible (branches, no deploys, no messages, no spending), don't loop on a stuck problem, never weaken a test, leave a trail. |
| **Decisions log** | `DECISIONS.md`, where each settled choice gets an entry and a change names the entry it replaces. A short block in `CLAUDE.md` tells every session to read it before changing course, so old rules stop fighting new ones. |
| **Usage in your status line** | Shows `5h 23% · week 41%` at the bottom of Claude Code. If you already have a status line, yours keeps showing instead; see [Settings](#settings) to add the numbers under it. |
| **`/handoff`** | Writes `HANDOFF.md` (goal, done, what's left, traps, questions, and a prompt to paste) and pushes the branch, so a fresh session on any machine picks up the job. Sleepover also mentions it once when a conversation passes 60% full. |
| **`/devices` and `sync`** | One private repository holds your CLAUDE.md, skills, agents and commands; `sync` copies it onto each machine. `/devices` walks you through that and through running Remote Control in auto mode on each machine. |

## Why it's small

Claude Code already does a lot of this, and most people don't know it. Sleepover uses those features instead of rebuilding them:

- **Waiting out the 5-hour limit is built in.** In a terminal session signed in with a Claude plan, Claude Code waits for the reset and continues the task by itself (up to three times in a row). See [Wait for a usage limit to reset](https://code.claude.com/docs/en/interactive-mode.md#wait-for-a-usage-limit-to-reset). So there's no "daisy-chain" script here.
- **"Keep going until it's actually done" is built in.** That's [`/goal`](https://code.claude.com/docs/en/goal.md). Sleepover helps you write a good goal line and lets the goal do the looping.
- **Unattended scripts can wait out limits too.** `claude -p` runs don't get the automatic wait, but the [`CLAUDE_CODE_RETRY_WATCHDOG`](https://code.claude.com/docs/en/errors.md#tune-retry-behavior) settings make them wait. `sleepover run` sets them for you, with a cap so a run waits out a 5-hour limit but gives up on a weekly one that's days away.

- **Talking between machines is built in.** Sessions running through [Remote Control](https://code.claude.com/docs/en/remote-control.md) can [message each other](https://code.claude.com/docs/en/cross-session-messaging.md) across your machines, and Remote Control can start new sessions in auto mode with one flag.

What Claude Code doesn't do on its own is stop **before** a limit, park questions when nobody's there, keep a decisions history, hand a job to a fresh session cleanly, or keep your setup the same on every machine. That's the part Sleepover adds.

## Install (once)

You need Claude Code and Python 3. Nothing else. It was tested with Claude Code 2.1.353; older versions may not pass usage numbers to the status line or may lack `/goal`, so update first if you're behind (`claude update`).

```
git clone https://github.com/b4k4kozmo/claude-code-sleepover
cd claude-code-sleepover
python3 sleepover.py install
```

On Windows use `py -3` or `python` in place of `python3`.

Before it changes anything, the installer lists exactly what it will write and asks you to confirm:

- `~/.claude/sleepover/`: the script, the rules, the templates and your settings
- `~/.claude/skills/sleepover/`, `handoff/` and `devices/`: the three commands. `/sleepover` and `/devices` only run when you type them. `/handoff` also runs when you say "hand this off", or after you agree to a suggestion to start fresh. If you already have a skill with one of those names, yours is left alone and Sleepover's goes in as `/sleepover-handoff`, `/sleepover-devices` or `/sleepover-kit`; the installer tells you which.
- `~/.claude/settings.json`: two hooks and the status line are added. Your other settings and hooks stay, and a backup is saved next to it as `settings.json.before-sleepover`.

Run `python3 sleepover.py install --dry-run` to see the new settings without writing anything. Add `--auto-mode` if you also want new sessions on this machine to start in auto mode by default (it's shown and asked like the rest, and uninstall puts your old setting back). Restart Claude Code afterward. You can delete the cloned folder once it's installed.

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

## Run it across several machines

If you have Claude Code on more than one computer (a desktop, a laptop, a handheld), you can make them work like one team. Type `/devices` and Claude walks you through it, or do it by hand:

**1. Same setup everywhere.** On your main machine:

```
python3 ~/.claude/sleepover/sleepover.py sync init ~/claude-setup
```

That copies your CLAUDE.md, skills, agents and commands into `~/claude-setup`. Look through it for anything private, then push it to a **private** repository. On every other machine, install Sleepover, clone that repository, and run:

```
python3 ~/.claude/sleepover/sleepover.py sync ~/claude-setup
```

Things to know about `sync`:

- **It goes one way:** from the shared folder into `~/.claude`. Make changes in the shared folder, commit and push, then run `sync` on each machine (or set `"sync_on_start": true` in the settings so it happens when a session starts). An edit made straight in `~/.claude` gets replaced at the next sync.
- **It replaces whole files.** Your CLAUDE.md on a machine becomes the shared one, not a mix of both. The file it replaced is kept in `~/.claude/sleepover/sync-backups/`, and moved to `~/sleepover-backups/` if you uninstall.
- **It never deletes anything,** and never touches `settings.json`, sign-ins or history, which stay per machine.
- **It skips Sleepover's own commands.** They hold paths for one machine, so each machine gets them from its own install. `sync --dry-run` shows what would change and whether the shared repository has changes you haven't pulled yet.

**2. Let each machine take jobs.** On each machine, in the folder you work in:

```
claude remote-control --permission-mode auto --spawn worktree --name "Desk"
```

Now you can start a session on that machine from your phone or [claude.ai/code](https://claude.ai/code). `--permission-mode auto` is the important part: without it, a session started from your phone can sit waiting for you to approve each step. `--spawn worktree` gives each session its own copy of the files (needs git). Keep the terminal open and the machine awake.

**3. One job per fresh session.** A conversation re-reads its whole history on every step, so a session that has run for days gets slow and expensive. When a job is done or a conversation gets long, type `/handoff`. Claude writes `HANDOFF.md`, commits and pushes the branch, and gives you a prompt to paste into a new session on any machine.

**4. Short messages between machines.** Sessions that run through Remote Control can [message each other](https://code.claude.com/docs/en/cross-session-messaging.md). Type `/list-agents` to see which ones are reachable. Use messages for short updates and `HANDOFF.md` plus git for the work itself.

## Settings

Edit `~/.claude/sleepover/config.json`:

| Setting | Default | Meaning |
|---|---|---|
| `safe_mode` | `"away"` | `"away"`: only unattended sessions stop. `"always"`: every session. `"off"`: never. |
| `weekly_stop_percent` | `90` | Stop unattended work at this much weekly usage. |
| `weekly_warn_percent` | `85` | Tell Claude to wrap up its current step. |
| `five_hour_stop_percent` | `null` | Usually leave this off: Claude Code waits for the 5-hour reset anyway. Set it if you share a 5-hour window with other sessions and want headroom. |
| `away_hours` | `16` | Away mode turns itself off after this long. |
| `usage_max_age_minutes` | `30` | Usage numbers that haven't moved for this long count as unknown. Safe mode does nothing on unknown numbers. |
| `handoff_hint_percent` | `60` | When a conversation you're in passes this much of its context, Claude mentions `/handoff` once. `null` turns it off. |
| `sync_folder` | `null` | Your shared setup folder. Set by `sync init` or `sync <folder>`. |
| `sync_on_start` | `false` | Pull and copy the shared setup each time a session starts. |
| `statusline_append_usage` | `false` | If you had your own status line, Sleepover runs yours and shows only its output. Set this to `true` to add a `5h 23% · week 41%` line under it. |
| `run_max_usage_wait_hours` | `5.5` | How long `sleepover run` waits for a limit to reset before it gives up. |

## What it can't do

- **It only acts on fresh usage numbers.** Claude Code shares your 5-hour and weekly percentages only with the status line, and only on Pro, Max and Ultra plans, after the first reply of a session. Sessions started from your phone through Remote Control and `claude -p` runs don't draw a status line, so they don't update the numbers. Sleepover treats numbers that haven't moved for 30 minutes as unknown, and on unknown numbers safe mode does nothing rather than guess. Leaving one terminal session open on any machine keeps the numbers fresh. API-key and cloud-provider users don't get these numbers at all; there, set a budget with `--max-budget-usd` instead.
- **It stops on the next tool call, not mid-sentence.** A session that's thinking without using tools finishes its reply first.
- **It can't keep your computer awake or answer permission prompts.** Use auto mode and your system's sleep settings for that.
- **Auto mode isn't always available.** Some organizations turn it off, and it needs a recent model. Without it, unattended runs stop at the first permission prompt.
- **Cloud sessions and Cowork don't read `~/.claude`.** Sleepover is for Claude Code on your own computer.
- **Tested on Linux.** macOS and Windows (Git Bash) should work. Please open an issue if they don't.

## Uninstall

```
python3 ~/.claude/sleepover/sleepover.py uninstall
```

This removes the hooks, Sleepover's own commands and `~/.claude/sleepover/`, and puts your settings back the way they were: your old status line, your old default mode if you used `--auto-mode`, and no `settings.json` at all if you didn't have one.

It never deletes anything of yours. A Sleepover command you edited, the files `sync` replaced, and the `settings.json` from before the install are moved to `~/sleepover-backups/<date>/`, and it tells you what it kept. Files `sync` copied into `~/.claude` stay; they're your own. `NEEDS-YOU.md`, `DECISIONS.md` and the block in `CLAUDE.md` stay in your projects; delete them if you don't want them.

## What's in here

| Path | What it is |
|---|---|
| `sleepover.py` | Everything: install, uninstall, the `/sleepover` switches, the status line, both hooks, `run` and `sync`. Python standard library only. |
| `skills/` | The `/sleepover`, `/handoff` and `/devices` commands that get installed. Each installed copy holds a `.sleepover-installed` file, which is how uninstall knows what it may remove. |
| `templates/RULES.md` | The overnight rules Claude gets while you're away. Edit the installed copy in `~/.claude/sleepover/` to make them yours. |
| `templates/NEEDS-YOU.md`, `templates/DECISIONS.md` | Starting files for each project. |
| `templates/CLAUDE-block.md` | The short block added to a project's `CLAUDE.md`. |
| `tests/` | Run `python3 -m unittest discover -s tests -v`. It works in a throwaway home folder, never your real settings. |

## How it works

- The **status line** gets your usage percentages from Claude Code, saves them to `~/.claude/sleepover/usage.json` with the time they last changed, then draws the line (or runs your old status line command). It also notes how full each conversation is, for the `/handoff` hint.
- A **PreToolUse hook** runs before each tool call. While you're away it turns questions into notes in `NEEDS-YOU.md`, and when the saved weekly number is past your line it ends the turn and writes why in `NEEDS-YOU.md`.
- A **SessionStart hook** gives Claude the overnight rules when a session starts, resumes or compacts while you're away.
- **Away mode** is a small file, `.claude/sleepover/on`, in the project. That folder has its own `.gitignore`, so it never gets committed. `sleepover run` sets away mode through an environment variable instead.

## License

MIT. Use it, change it, share it.
