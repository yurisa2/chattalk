# Tasks

## 1. Worker loop

- [x] 1.1 (F1, F11) `--timeout` and `ct prompt --wait` accept 1 to 570; above exits 64. Prompt
  default stays 120. `--wait N` prints the loop and the tool timeout `(N+30)*1000`; NEXT line
  adds `# tool timeout >= ...` when N is over 120. Tests: default prompt has no tool timeout;
  `--wait 540` text; 600 exits 64 with the range; NEXT comment present only over 120.
- [ ] 1.2 (F1) Live check before any doc recommends a long wait: run a 150 s `ct next` under the
  owner's opencode and a 570 s one under Claude Code with `timeout: 600000`; record results in
  `docs/agents.md`. Not a CI test; if opencode kills at 120 s, docs say so.
  NOT DONE (needs the owner's live agents): the opt-in wait itself is built and unit-tested
  (task 1.1); the two live runs are still open, so docs keep the long wait unverified.
- [x] 1.3 (F5, F11) `NEXT:` line on `next`, `done`, `error`, `flush`, `reply`, `ping`, `leave`;
  ORCH commands end with `NEXT: ct orch-next`; exit 5 prints the join command. `NO_ORDER` JSON
  adds `you` and `next`. Tests: each command's last line; JSON line still parses; ORCH status
  line; exit 5 line.
- [x] 1.4 (F5) Loop contract text and first-line rule in `ROLE_WORKER` and `ct prompt`, plus the
  recovery line, from shared constants. Tests: text present with the name; ct never writes
  AGENTS.md.
- [x] 1.5 (F9) HELLO every 120 s while waiting; `JOIN_FAILED` after 30 min. Tests (fake clock):
  ORCH answering after 5 min joins with no exit 5; 30 min gives exit 5 with join NEXT.
- [x] 1.6 (F7) Note auto-fit with `note_cut`, `note_kept`, `note_was` in stdout and RESULT, a
  character-boundary cut, and the REPLY (k/n) parts. Tests: 3,000 ASCII; 2,000 three-byte
  characters; 8-part overflow falls back to cut only; ORCH sees the fields.
- [x] 1.7 (F8) `print_started` in handoff; re-delivery of an unprinted order. Tests: kill (raise)
  after claim and before write gives the same order and exit 0; kill after `print_started` gives
  exit 3 with the `--resume-active` NEXT.

## 2. Liveness

- [ ] 2.1 (F3) `STATUS` frame type; `hb` in HELLO; profile defaults (AgentNtfy 600, others 0);
  `ct join --heartbeat`. Tests: cadence with fake clock per profile; none while JOINING; a
  1.3-style receiver drops STATUS and ignores `hb`.
- [ ] 2.2 (F2, F10) `ct ping`, `ct leave`, `ct orch-retire`; `LEFT` exit 6. Tests: each command;
  leave then next; retire then no alert; new-inst HELLO clears the mark.
- [ ] 2.3 (F6) Persist `last_seen`; init to now on load and on lease takeover;
  `orch-status` shows it. Tests: restart keeps it; takeover resets it; no alert burst.
- [ ] 2.4 (F2, F3, F6, F10, F13) Silent check: armed by first STATUS, `hb` over 0, threshold
  `max(1500, 2.5*hb)`, skip with ACKed open order, retired, left or superseded; key
  (worker, inst); page line at threshold and ALERT after 10 more minutes; run inside
  `ct orch-next` and `ct watch`. Tests: 40-minute order never alerts; unarmed never alerts;
  patrol `orch-next` returns STALLED; new inst alerts again; back-before-grace sends no ALERT.
- [ ] 2.5 (F12) `call_started_at` and `call_timeout`; `stuck` state and `STALLED kind=stuck`.
  Tests: ping at timeout + 61 s says stuck; at timeout + 59 s says idle.

## 3. Docs and release

- [ ] 3.1 README, `docs/agents.md` (prompt-only loop, compaction note, verified tool limits,
  heartbeat cost, real alert latency), `roles/*.md`, `ct role worker/orch`; bump release to 1.4.0.
- [ ] 3.2 Full pytest passes locally; `openspec validate --all` passes; CI green on main.
