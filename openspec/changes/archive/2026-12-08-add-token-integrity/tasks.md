# Tasks

## 1. Token format

- [x] 1.1 `ct2_` mint and verify (8-char base32 check); `TOKEN_DAMAGED` exit 6; `ct1_` accepted
  with a warning; `ct mint --format ct1` for transition. Tests: round trip; every single-char
  change in body or check refused; ct1 still decodes.
- [x] 1.2 `--token-file` and `CT_TOKEN` on `ct join` (and `mint`/`prompt` readers); both
  `--token` and `--token-file` exit 64; whitespace trimmed. Tests for each.

## 2. Fleet id and join failure

- [x] 2.1 Print fleet id in `ct join`, `ct next` JSON, `JOIN_FAILED`, `ct orch-status`, `ct prompt`.
  Tests: same id on both sides for one token, different for a damaged ct1 topic.
- [x] 2.2 `orch_seen` tracking and the "no ORCH seen on this fleet: check the token" hint with
  NEXT join command. Test: worker on an empty topic gets the hint; with LEASE seen it does not.

## 3. Prompt and docs

- [x] 3.1 `ct prompt --token-file`: save-once line, join with `--token-file .ct-token`, expected
  fleet id. Test: printed text.
- [x] 3.2 README, `docs/agents.md`, SECURITY.md (token file mode 0600, never committed;
  `.ct-token` in .gitignore), roles; bump release to 1.5.0.
- [x] 3.3 Full pytest passes; `openspec validate --all` passes; CI green on main.
