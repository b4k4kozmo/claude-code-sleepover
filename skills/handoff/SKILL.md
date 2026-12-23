---
name: {{CMD:handoff}}
description: Writes HANDOFF.md so a fresh Claude Code session, on this machine or another one, can pick up this job where it stopped. Use when the user types /{{CMD:handoff}} or says "hand this off", or when Sleepover says the conversation is getting full and the person agrees.
argument-hint: "[what the next session should focus on]"
---

A long conversation re-reads its whole history on every step, so it gets slower and uses more of your limits. A fresh session that starts from a short handoff note is cheaper and sharper. This skill writes that note and gets the work into a state another session, or another machine, can pick up.

Extra focus from the person, if any: $ARGUMENTS

## 1. Get to a safe point

Finish the step you're on. Run the project's checks if it has them. If something is half done, leave it in a state that builds, or note exactly what's broken.

## 2. Write HANDOFF.md in the project's root folder

Replace any older HANDOFF.md. Keep it under about 80 lines, in plain words:

```
# Handoff: <job in a few words>
Written: <date and time>, branch: <branch>, last commit: <short hash>

## Goal
<what done looks like, and the check that proves it>

## Done
- <finished pieces, each with where it lives>

## Left, in order
1. <next step, specific enough to start without asking>

## Watch out for
- <traps, flaky tests, things that look wrong but are on purpose>

## Questions for the person
- <open questions, with the option you'd pick>

## Start the next session with
<one paste-ready prompt, for example: Read HANDOFF.md, then continue from "Left, in order". Check DECISIONS.md before changing an approach.>
```

Point to files instead of pasting them. Never put passwords, keys or tokens in it.

## 3. Save the work where the next session can reach it

- If the project uses git: commit the work and HANDOFF.md on the current branch (never on the main shared branch while the person is away) and push the branch if it has a remote, so another machine can pull it. If the repository is public, ask before committing HANDOFF.md, and offer to keep it out of git instead.
- Add anything still open to NEEDS-YOU.md if that file exists.

## 4. Tell the person how to continue, in a few lines

- **Same machine:** `claude --permission-mode auto "Read HANDOFF.md and continue"` in this folder.
- **Another machine:** pull the branch there first, then the same command. From a phone, start a new session on that machine through Remote Control and paste the prompt from the handoff.

Then stop. Don't start the next job in this conversation.
