# self-healing-dispatch Specification

## Purpose

TBD - created by archiving change add-self-healing-dispatch. Update Purpose after archive.

## Requirements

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

### Requirement: Fleet roster
Every `ct orch-next` and `ct orch-status` run SHALL print a roster of all non-retired workers in
`fleet.json`: name, last seen age, shown state, open order count and done count. The same data
MUST be in the JSON output as `roster` (one object per worker with `name`, `last_seen_age`,
`state`, `open`, `done`, `silent`). The roster is read from `fleet.json`, so ORCH needs no memory
of earlier rounds and a worker that posted nothing this round is still listed. A retired worker
SHALL NOT appear in the roster.

#### Scenario: Agent silent for a day
- **GIVEN** RAKU last posted 27 hours ago and QWEN posted a minute ago
- **WHEN** ORCH runs `ct orch-next` in a fresh chat
- **THEN** the roster lists both RAKU (age 27h) and QWEN (age 1m)

#### Scenario: Worker with zero orders
- **GIVEN** a joined worker with no orders and a STATUS idle 2 minutes ago
- **WHEN** ORCH runs `ct orch-status`
- **THEN** it is listed with `open` 0, `done` 0 and `state` idle

#### Scenario: Fleet with all workers live
- **GIVEN** every worker posted within the threshold
- **WHEN** ORCH runs `ct orch-next`
- **THEN** no worker is marked SILENT and no SILENT action line is printed

### Requirement: Silent threshold
A worker whose last seen age is longer than the silent threshold SHALL be marked `SILENT` in the
roster. The default is 60 minutes and `--silent-after MIN` on `ct orch-next` and `ct orch-status`
changes it. A worker at exactly the threshold is not SILENT. A SILENT worker is handed off by
`Silent-worker handoff`, using the same threshold in `ct orch-next`.

#### Scenario: Past the threshold
- **GIVEN** the threshold is 60 minutes and BIGPICKLE was last seen 61 minutes ago
- **WHEN** ORCH runs `ct orch-next`
- **THEN** BIGPICKLE is SILENT and its open orders are handed off to the pool

#### Scenario: Exactly at the threshold
- **GIVEN** the threshold is 60 minutes and CODEX was last seen exactly 60 minutes ago
- **WHEN** ORCH runs `ct orch-next`
- **THEN** CODEX is not SILENT and none of its orders move

#### Scenario: Flag changes the threshold
- **WHEN** ORCH runs `ct orch-next --silent-after 10` and a worker was last seen 11 minutes ago
- **THEN** that worker is SILENT

### Requirement: Retired workers are not live load
STATUS frames from a retired worker SHALL NOT change its `last_seen`, its state or the roster, and
its open orders MUST NOT count as live load for refill or `STALLED`. Each open order of a retired
worker SHALL be listed as `dead` in the output, and the next healing step in `ct orch-next` MUST
cancel it by oid and re-issue it to the pool once.

#### Scenario: Retired agent still posts STATUS
- **GIVEN** HUANG was retired with `ct orch-retire HUANG` and still sends STATUS idle
- **WHEN** ORCH runs `ct orch-next`
- **THEN** HUANG is not in the roster, is not counted as an idle worker to refill, and its 2 open
  orders are listed dead, cancelled and re-issued to the pool

### Requirement: Action lines
`ct orch-next` SHALL print short `action` lines that ORCH can follow as written, one per event,
and put the same lines in its JSON as `actions`. A SILENT worker gives, for example, `SILENT RAKU
27h: 9 orders moved to pool; ask owner to paste a fresh prompt for RAKU`. A retired worker with
open orders gives `DEAD HUANG: 2 orders cancelled and moved to pool`. A run with nothing to do
prints no action line.

#### Scenario: Silent worker line
- **GIVEN** RAKU is silent for 27 hours with 9 open orders
- **WHEN** ORCH runs `ct orch-next`
- **THEN** one action line says `SILENT RAKU 27h: 9 orders moved to pool; ask owner to paste a
  fresh prompt for RAKU`
