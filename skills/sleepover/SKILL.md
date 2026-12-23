---
name: {{CMD:sleepover}}
description: Turns Sleepover on or off for this project, or shows its status.
argument-hint: "on | off | status"
disable-model-invocation: true
---

The person typed `/{{CMD:sleepover}} $ARGUMENTS`. Sleepover lets this session keep working while they're away. The script below does the switching; you never edit its settings files yourself.

Run commands from the project's root folder. The script is:

```
{{SLEEPOVER}}
```

## /{{CMD:sleepover}} on (or no argument)

1. Run the script with `on`. It adds NEEDS-YOU.md, DECISIONS.md and a short CLAUDE.md section if they're missing, and switches away mode on for this project.
2. Read the file `RULES.md` that sits next to the script, and follow it from now on.
3. If the person hasn't said what done looks like, ask once, then write it as a `/goal` line they can paste, for example:
   `/goal all tests in tests/ pass and NEEDS-YOU.md lists what's left, or stop after 40 turns`
4. Tell them, in a few lines:
   - press Shift+Tab until the mode reads auto, so tool calls don't wait for a click
   - paste the `/goal` line to start
   - leave this terminal open and keep the computer from sleeping
   - the usage it shows now, and that it stops for the week at the line in their sleepover settings

## /{{CMD:sleepover}} off

1. Run the script with `off`.
2. Read NEEDS-YOU.md and give a short summary: open questions first, then blocked items, then what got done. Don't repeat the whole file.

## /{{CMD:sleepover}} status

Run the script with `status` and pass the result on in plain words.
