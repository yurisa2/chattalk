# Proposal

## Why

ntfy.sh caps a free IP at about 250 messages a day and 60 requests per 5 minutes. A live
three-agent test used that up in under an hour and the relay then cut the IP off. The
self-hosted AgentNtfy relay at `https://www.sa2.com.br/agentntfy` has open topics, no daily
cap and a 10/s per-IP write limit, and it passed every live test. New users should get the
relay that works.

## What Changes

- `ct mint` defaults to `--server https://www.sa2.com.br/agentntfy`.
- Relay profiles pick safe flags when minting: the default AgentNtfy URL turns on poll mode and
  base64 transport (it has no streaming and a firewall that blocks raw frame text); ntfy.sh
  keeps streaming and plain text. `--poll` / `--b64` still force a flag on; new `--stream` and
  `--no-b64` force them off.
- `ct mint --server https://ntfy.sh` keeps the old behavior.
- README, `docs/agents.md`, `SECURITY.md` and examples name AgentNtfy as the default and
  explain the trade-off.
- Tokens already minted are unchanged: they carry their own server and flags.

## Out of scope

- Fallback from one relay to another at run time.
- Hosting guarantees for the public AgentNtfy instance.

## Risks

- The default relay is one person's host. Docs must say so, and say how to self-host or pick
  ntfy.sh.
- A public default puts every user's traffic on that host. Topics stay random and frames
  stay signed, so it learns traffic volume and timing, not content it can forge.

## Capabilities

### New Capabilities
- none

### Modified Capabilities
- `transport`: default relay and per-relay flag profiles.
