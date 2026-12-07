# Tasks

## 1. Mint defaults

- [x] 1.1 Add `RELAY_PROFILES` and make `https://www.sa2.com.br/agentntfy` the `mint` default.
  Tests: plain `ct mint` gives AgentNtfy with poll and b64; `--server https://ntfy.sh` gives
  stream and plain; an unknown server gives stream and plain.
- [x] 1.2 Add `--stream` and `--no-b64` (mutually exclusive with `--poll` and `--b64`).
  Tests: each override beats the profile; argparse rejects both of a pair.
- [x] 1.3 Test that a token minted in v1.1.0 style (no `p`/`e` keys, ntfy.sh) still decodes to
  streaming and plain text.

## 2. Docs

- [x] 2.1 Update README (quick start, options), `docs/agents.md`, `SECURITY.md` (default relay is
  a personal host; how to self-host or pick ntfy.sh) and `examples/kickoff-prompts.md`.
- [x] 2.2 Full pytest passes locally; `openspec validate --all` passes; CI green on main.
