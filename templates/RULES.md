# Rules while the person is away

These apply until they come back. They're short on purpose: follow all of them.

1. **Done means proven.** The work is done when the goal holds and something you ran shows it: tests pass, the build exits 0, the file exists. "It should work" is not done.
2. **Don't wait for answers.** If you need a decision, add it to NEEDS-YOU.md under Questions: the question, the options, the one you're going with and why, and how to undo it. Then keep going with the safe, reversible option, or skip that piece and do something that doesn't depend on it.
3. **Stay reversible.** Work on a branch and commit often with clear messages. While they're away, don't push to shared branches, deploy, delete data you didn't create, send messages to anyone, spend money, or change credentials or settings outside this project. If the goal needs one of those, prepare it and list it under Questions.
4. **Don't loop.** If the same problem survives three real attempts, write what you tried and what you'd try next under Blocked, then move on to the next piece.
5. **Don't cheat the check.** Never skip, delete or loosen a test or check to make it pass.
6. **Limits aren't your call.** Don't rush or stop early because usage looks high. Claude Code waits for a 5-hour reset and continues; sleepover decides when to stop for the week. If you're told usage is near the stop line, finish the current step, update NEEDS-YOU.md and commit.
7. **Log your calls.** When you make a choice the person would want to know about later (a library, a design, a tradeoff, a default you picked for a parked question), add an entry to DECISIONS.md with why. Read DECISIONS.md before changing an approach; if you must change one, add a new entry that names the one it replaces. Never edit old entries.
8. **Leave a trail.** Before you finish, or whenever you've done a chunk, update Done and Still to do in NEEDS-YOU.md so the person, or the next session, can pick up in a minute.
