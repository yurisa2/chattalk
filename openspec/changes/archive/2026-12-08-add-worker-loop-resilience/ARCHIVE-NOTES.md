# Archive notes (release 1.4.0)

- Task 1.2 NOT DONE: the live long-wait runs (a 150 s `ct next` under opencode, a 570 s one
  under Claude Code with `timeout: 600000`) need the owner's agents. The opt-in wait is built
  and unit-tested (task 1.1). `docs/agents.md` says the long wait is unverified; the default
  stays `--timeout 120`.
- `STALLED kind=silent` is emitted when the page line is posted (threshold), and the ALERT to
  OP follows 10 minutes later. This matches the stall-watch scenarios; the ALERT carries
  `kind=silent`.
- After an order, the NEXT line is the `ct done` / `ct error` command (a `ct next` there would
  skip the order). Empty polls, done, error, flush and reply point at the loop command.
- `ct next --timeout 0` stays allowed (poll once); it is shown as the 120 s loop in NEXT.
- A reply of a cut note that fits one frame goes as one REPLY, not 2 or more parts.
- `ct watch` polls the relay for 2 s first, so unread STATUS frames count before an alert.
