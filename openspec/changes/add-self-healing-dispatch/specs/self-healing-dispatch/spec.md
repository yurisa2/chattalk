## ADDED Requirements

### Requirement: Re-send unacknowledged orders
During `ct orch-next`, an ORDER still DISPATCHED with no ACK 10 minutes after its last publish
SHALL be published again with the same id and body, at most 3 times. Workers MUST treat a repeat
of an order they already queued or finished as a no-op.

#### Scenario: First publish lost
- **GIVEN** an ORDER to CODEX that the relay never delivered
- **WHEN** ORCH runs `orch-next` 11 minutes later
- **THEN** the same ORDER is published again and CODEX runs it once

### Requirement: Lost orders
An ORDER still DISPATCHED longer than the relay retention window (default 3 h, set per relay
profile) SHALL be marked TERMINAL outcome `LOST` and re-issued once as a new attempt with
`--retry-of` semantics, to the same worker if it was seen in the last 25 minutes, else to the pool.

#### Scenario: Order older than the relay keeps
- **GIVEN** RAKU's ORDER has been DISPATCHED for 7 hours
- **WHEN** ORCH runs `orch-next`
- **THEN** it is marked LOST and a new attempt with the same task and focus is dispatched

### Requirement: Silent-worker handoff
When a worker passes the silent limit of `worker-liveness`, `ct orch-next` SHALL cancel each of
its open orders with a CANCEL by oid, mark them CANCELLED reason `silent`, and re-issue each to
the pool once. Held orders keep their dependencies.

#### Scenario: Agent gone for hours
- **GIVEN** BIGPICKLE is silent for 2 hours with 11 open orders
- **WHEN** ORCH runs `orch-next`
- **THEN** all 11 are cancelled for BIGPICKLE and 11 pool orders are published

### Requirement: Pool orders
`ct orch-order --to ANY` SHALL publish the ORDER to `*` with `pool=1` and no target instance.
Any joined worker MAY accept it. Pool orders MUST still obey `halt_epoch` and dependencies.

#### Scenario: Any idle worker
- **GIVEN** RAKU and QWEN are idle
- **WHEN** ORCH sends one pool ORDER
- **THEN** exactly one of them runs it

### Requirement: First ACK wins
A worker that takes a pool order SHALL publish ACK, then read the relay for up to 15 seconds. If
the relay holds an earlier ACK for that order from another worker, it MUST drop the order without
a RESULT. ORCH SHALL record the first ACK on the relay as the owner and CANCEL any other claimer.

#### Scenario: Two claim at once
- **GIVEN** QWEN and RAKU both ACK one pool order and QWEN's ACK is first on the relay
- **WHEN** both read the relay
- **THEN** QWEN runs it, RAKU drops it, and ORCH records QWEN
