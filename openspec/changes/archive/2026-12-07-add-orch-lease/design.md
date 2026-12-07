# Design

## Context

Handle ownership for workers already uses an instance id, a generation and SUPERSEDE.
ORCH has no such check, and every fleet member shares one HMAC key, so the key cannot tell
two ORCHs apart. A lease is the smallest fix that works over a lossy pub/sub relay.

## Decisions

1. **Time base.** Freshness uses the receiver's clock and the frame `ts`, with the same
   +-120 s skew rule as HELLO. ttl defaults to 60 s, renew every 20 s, so two lost renewals do
   not cost the lease.
2. **Claim wait of one ttl** at start, reading with `since` one ttl back, so a fresh ORCH
   sees a live holder's last renewal. Cost: start-up takes up to 60 s.
3. **Tie-break** on `orch_inst` string order (time prefix, then random), checked on every
   LEASE seen. The loser drops to standby without sending anything.
4. **Fencing key on existing frames.** `lease` is a new body key on JOIN_ACK, SUPERSEDE,
   ORDER, CANCEL, REPLY and ALERT, so no layout change; LEASE is the only new type.
5. **Standby is passive.** It keeps reading (to see expiry) but its handlers return before
   any state change. One-shot CLI commands check `lease_seen` in `fleet.json` and refuse with
   `LEASE_HELD` (exit 6).
6. **Takeover without state transfer.** A new holder starts from its own `fleet.json`.
   Workers re-HELLO on a higher lease, so the worker table rebuilds in one round. Old open
   attempts are reported to OP in the takeover ALERT as "unknown"; OP decides.
7. **Cost control.** `--lease-ttl` sets ttl; docs suggest 600 s on ntfy.sh (about 430 frames a day).

## Risks

- Clock skew over 120 s breaks freshness, same as HELLO today.
- A partition where the holder can publish but not read could keep two holders until the
  next LEASE crosses; fencing makes workers follow the higher epoch, so at worst the old one
  is ignored.
