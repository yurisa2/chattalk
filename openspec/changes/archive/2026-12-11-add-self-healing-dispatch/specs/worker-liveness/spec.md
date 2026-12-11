## ADDED Requirements

### Requirement: State follows orders
ORCH SHALL derive each worker's shown state from its orders as well as its STATUS: an ACK sets the
worker to `working`; while the worker holds a CLAIMED order, `ct orch-status` and the `STALLED`
and refill logic MUST show `working`, whatever its last STATUS said. The worker SHALL show `idle`
only after a STATUS newer than its last RESULT or ERROR, with no CLAIMED order open.

#### Scenario: Long order after an idle heartbeat
- **GIVEN** CODEX sent STATUS idle, then ACKed order of0dcabd0 and works on it for 30 minutes
- **WHEN** ORCH runs `ct orch-status`
- **THEN** CODEX shows `working` with oid of0dcabd0, not `idle`

#### Scenario: Idle after finishing
- **GIVEN** CODEX sent RESULT for its only order
- **WHEN** it later sends STATUS idle from `ct next`
- **THEN** ORCH shows CODEX as `idle`

#### Scenario: Old idle heartbeat arrives late
- **GIVEN** CODEX's STATUS idle has a `ts` older than its latest ACK
- **WHEN** ORCH reads it
- **THEN** CODEX stays `working`

### Requirement: Working heartbeat after claim
A worker SHALL send one STATUS `state=working` with the oid right after it ACKs an order, so
`last_seen` and the shown state change at claim time, not at the next `ct next` call.

#### Scenario: Claim updates the channel
- **WHEN** QWEN claims an order inside `ct next`
- **THEN** the relay has its ACK followed by a STATUS working for that oid
