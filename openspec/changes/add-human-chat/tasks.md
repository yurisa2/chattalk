# Tasks

## 1. Transport

- [ ] 1.1 `stream()` yields relay metadata (`time`, `title`, `tags`); mock relay supports Title
  and Tags headers. Tests: tags round-trip; existing callers unchanged.
- [ ] 1.2 `publish_plain(text, title, tags)` with parts `(k/n)`, 429 rules, secret check, no
  base64. Tests: split at the limit; refuses text containing the key; 403 reported, not retried.

## 2. Detection and addressing

- [ ] 2.1 Human-line detection and once-per-id handling in the poll loop. Tests: plain line ->
  human; `ct-mirror` line skipped; `B64:` and CT1 lines unchanged; same id twice handled once.
- [ ] 2.2 Addressing (`@NAME`, `@ALL`, `@ORCH`, none; case-insensitive; 4,000-char cut). Tests
  for each case.

## 3. ORCH

- [ ] 3.1 `HUMAN` event; `HUMAN` in default `wake_on`; turn prompt mentions `orch-reply --human`.
  Tests: patrol `orch-next` returns it; `run-orch` starts one turn for it.
- [ ] 3.2 Plain `!status` / `!halt` / `!resume` with relay-id idempotency, 120 s freshness and
  lease check; plain reply. Tests: halt from a plain line; repeat is a no-op; old line ignored.
- [ ] 3.3 `ct orch-reply --human`. Test: publishes a tagged, titled plain line.

## 4. Workers

- [ ] 4.1 `human_inbox`; `ct next` returns it with exit 7 only between orders. Tests: not during
  an active order; before the next order; JSON `kind=human`.
- [ ] 4.2 `ct reply --name <W>`. Test: tagged plain line titled with the handle.
- [ ] 4.3 `run-worker` handles inbox items between orders via `CT_HUMAN_TEXT` and `REPLY=`.
  Test with a fake agent command.

## 5. Docs and release

- [ ] 5.1 Update `ct role worker`, `ct role orch`, `ct prompt`, README, `docs/agents.md`,
  `SECURITY.md` (unsigned human lines) and `roles/*.md`. Bump release to 1.3.0.
- [ ] 5.2 Full pytest passes locally; `openspec validate --all` passes; CI green on main.
