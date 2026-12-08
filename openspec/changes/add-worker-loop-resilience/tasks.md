# Tasks

## 1. Worker loop

- [ ] 1.1 `ct next` default timeout 540, cap 590 with a stderr note. Tests: default; cap.
- [ ] 1.2 `NEXT:` line on `next`, `done`, `error`, `flush`, `reply` (loop or recovery command).
  Tests: each command's last line; JSON line still parses.
- [ ] 1.3 Join retries every 60 s while waiting; `JOIN_FAILED` after 30 min. Tests (fake clock):
  ORCH answering after 5 min joins the worker with no exit 5; 30 min gives exit 5.
- [ ] 1.4 Note auto-fit in `ct done`. Tests: 3,000-char note publishes with `…(cut)`, exit 0.
- [ ] 1.5 Recovery line in `ROLE_WORKER` and `ct prompt`. Test: text present with the name.

## 2. Liveness

- [ ] 2.1 `STATUS` frame type; worker sends it every 600 s while waiting in `ct next`. Tests:
  cadence with fake clock; not sent while JOINING; a 1.3-style receiver drops it.
- [ ] 2.2 ORCH `last_seen` per worker; `orch-status` shows `last_seen` and age. Tests.
- [ ] 2.3 `kind=silent` stall at 25 min: STALLED event, one ALERT to OP, one plain page line,
  report once per silent period, none for superseded workers. Tests for each.

## 3. Docs and release

- [ ] 3.1 README, `docs/agents.md` (prompt-only loop, compaction note, heartbeat cost),
  `roles/*.md`, `ct role worker/orch`; bump release to 1.4.0.
- [ ] 3.2 Full pytest passes; `openspec validate --all` passes; CI green on main.
