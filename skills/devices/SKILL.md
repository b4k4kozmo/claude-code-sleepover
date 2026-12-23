---
name: {{CMD:devices}}
description: Sets up Claude Code to work across several of your machines, with one shared setup and Remote Control in auto mode.
argument-hint: "[status | new machine | share setup]"
disable-model-invocation: true
---

The person typed `/{{CMD:devices}} $ARGUMENTS`. Help them run Claude Code on more than one machine. The Sleepover script is:

```
{{SLEEPOVER}}
```

Work through what applies, one part at a time. Show each command before you run it, and ask before anything that changes another machine, a repository or their settings.

## 1. One shared setup for every machine

Their CLAUDE.md, skills, agents and commands can live in one PRIVATE git repository, cloned on each machine. settings.json, sign-ins and history stay per machine.

- **First machine:** run the script with `sync init <folder>`, for example `sync init ~/claude-setup`. It copies their current CLAUDE.md, skills, agents and commands there. Read the copied files and point out anything that looks private (names, addresses, keys) before it goes anywhere. Then help them make a **private** repository and push the folder. Never make it public.
- **Every other machine:** clone that repository, then run the script with `sync <cloned folder>`. It copies the shared files into ~/.claude, keeps a backup of anything it replaces, and never deletes.
- **Later changes:** edit in the shared folder, commit and push, then run the script with `sync` on each machine. If they want this done at every session start, they can set `"sync_on_start": true` in `~/.claude/sleepover/config.json`.

## 2. Let each machine take jobs while they're away

On each machine, in the folder they work in, they start the Remote Control server:

```
claude remote-control --permission-mode auto --spawn worktree --name "<machine name>"
```

- `--permission-mode auto` lets new sessions work without a click for each step. Without it, a session started from the phone can sit waiting for approval.
- `--spawn worktree` gives each session its own copy of the files so jobs don't collide (needs a git repository; leave it out otherwise).
- Keep that terminal open and the machine awake.

Optional: `install --auto-mode` with the Sleepover script also makes auto the default in that machine's user settings.

## 3. Pass work between machines

- One job per fresh session. When a job is done or the conversation is getting long, `/{{CMD:handoff}}` writes HANDOFF.md and pushes the branch; a new session on any machine starts from it.
- Sessions on different machines can message each other when both run through Remote Control (`/list-agents` shows who's reachable). A message is plain text, so use it for short updates; use HANDOFF.md and git for the work itself.

## 4. One prompt for a new machine

Offer this, filled in with their repository address, to paste into Claude Code on the new machine:

> Set this machine up like my others. Clone my private setup repository <address> to ~/claude-setup. Then clone https://github.com/b4k4kozmo/claude-code-sleepover, show me what its installer will write, and run `python3 sleepover.py install` only after I say yes. Then run `python3 ~/.claude/sleepover/sleepover.py sync ~/claude-setup` and tell me the Remote Control command to start.

## status

Run the script with `status` and `sync --dry-run`, and report: which shared folder this machine uses, whether it's up to date, and whether usage numbers are fresh.
