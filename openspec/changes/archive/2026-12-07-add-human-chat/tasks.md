# Tasks

## 1. CLI contract

- [x] 1.1 `EXIT_CODES` table; parser subclass exits 64 on usage errors; `main()` maps quota 75,
  no-active 8, `CtError` 6, other exceptions 70 (`CRASH:`). Tests: each code; `mint --poll
  --stream` is 64; `ct done` with no order is 8; a forced crash is 70.
- [x] 1.2 `NOT_JOINED` (exit 6, hint to join) for any handle command before `ct join`. Test:
  `next`, `done`, `say` on an empty home give no traceback.
- [x] 1.3 Banner shows the release; help text on every subcommand and flag. Tests: banner has
  `RELEASE`; walk the parser for missing help.
- [x] 1.4 `EXIT_CODES`, `EVENTS` and `RESULT_FORMAT` constants build `ROLE_WORKER`, `ROLE_ORCH`,
  the order prompt and `ct prompt`; ROLE_ORCH is short lines. Tests: every code and event
  appears; no ORCH role line over 100 chars; prompt and role share the result line.

## 2. Transport

- [x] 2.1 `stream()` yields relay metadata (`time`, `title`, `tags`); mock relay supports Title
  and Tags headers and a `time` override. Tests: tags round-trip; existing callers unchanged.
- [x] 2.2 `publish_plain(text, title, tags)` with parts `(k/n)`, 429 rules, secret check, no
  base64. Tests: split at the limit; refuses text containing the key; 403 reported, not retried.

## 3. Detection and addressing

- [x] 3.1 Human-line detection and once-per-id handling in the poll loop. Tests: plain line ->
  human; `ct-mirror` line skipped; `B64:` and CT1 lines unchanged; same id twice handled once.
- [x] 3.2 Addressing (`@NAME`, `@ALL`, `@ORCH`, none; case-insensitive; 4,000-char cut). Tests
  for each case.

## 4. ORCH

- [x] 4.1 `HUMAN` event; `HUMAN` in default `wake_on`; turn prompt mentions `ct reply --name
  ORCH`. Tests: patrol `orch-next` returns it; `run-orch` starts one turn for it.
- [x] 4.2 Plain `!status` / `!halt` / `!resume` / `!help` with relay-id idempotency, 120 s
  freshness and lease check; plain-word replies through `plain_outbox`; unknown `@NAME` reply.
  Tests: halt from a plain line and its wording; repeat is a no-op; old line ignored; help text;
  unknown name lists joined agents; a standby stays silent.
- [x] 4.3 `ct reply --name <H>` for workers and ORCH; `ct orch-reply --human` alias; title
  `<HANDLE> (<role>)`. Tests: tagged, titled plain line for both; alias works; `(k/n)` first.

## 5. Workers

- [x] 5.1 `human_inbox`; `ct next` returns it with exit 7 only between orders. Tests: not during
  an active order; before the next order; JSON `kind=human`; old state files still load.
- [x] 5.2 `run-worker` handles inbox items between orders via `CT_HUMAN_TEXT` and `REPLY=`.
  Test with a fake agent command.

## 6. Docs and release

- [x] 6.1 Update README (order, titles, human chat), `docs/agents.md`, `SECURITY.md` (titles,
  unsigned human lines, per-user path), `roles/*.md` (all exits, all events),
  `examples/kickoff-prompts.md` (no checkout). Tests that check these files.
- [x] 6.2 Bump release to 1.3.0, archive the change, full pytest passes locally,
  `openspec validate --all` passes, CI green on main.
