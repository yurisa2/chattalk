# Design

## Context

Attempts live in `fleet.json` with a state but no timestamps, so "how long has this been
claimed" cannot be answered today. ORCH already emits events and can send `ALERT` frames to OP.

## Decisions

1. **Timestamps on transitions.** Set `dispatched_at` when publish returns 2xx (or when the
   attempt leaves `DISPATCHING` through an early ACK) and `claimed_at` on the first ACK. Use
   ORCH's clock only; worker `ts` values are not trusted for ages.
2. **`ct watch` is a one-shot check.** It reads `fleet.json` under `state.lock`, marks
   `stall_alerted[kind] = true`, queues the ALERT in `pending_controls`, and flushes. Run it
   from a loop, cron or `orch-next` caller, and `add-run-orch-daemon` calls it every cycle. *Alternative:* fold it into
   `orch-next` on every call; rejected because callers poll at very different rates.
3. **ALERT reuses the existing type.** Body `oid=..;worker=..;kind=no_ack|no_result;age=<s>`
   plus a short `text`. Old OP clients show it as a normal ALERT.
4. **Old fleets.** Attempts without timestamps get them on first `watch` (set to now), so
   upgrading never fires a burst of alerts.

## Risks

- A long but healthy task trips `no_result`. The limit is per run, and the alert is advice only.
