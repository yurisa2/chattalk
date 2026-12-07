# handle-ownership Specification

## Purpose

Decides which running instance owns a worker handle, so one name never does work twice.

## Requirements

### Requirement: Joining
`OP` and `ORCH` MUST NOT send HELLO. A worker handle SHALL match `[A-Z][A-Z0-9_]{1,15}`. A
joining worker SHALL create `inst=<13-digit epoch ms>-<4hex>`, enter `JOINING` with
`gen=null`, and send HELLO with the same `inst` and a fresh `ts` after 0, 15, 30, 60, 60 s
(5 tries) until a matching `JOIN_ACK(inst, gen, halt_epoch)` arrives, else `JOIN_FAILED`.

#### Scenario: Lost JOIN_ACK
- **GIVEN** ORCH accepted a HELLO but its JOIN_ACK was lost
- **WHEN** the worker retries HELLO with the same `inst`
- **THEN** ORCH resends JOIN_ACK with the same `gen`

### Requirement: HELLO acceptance and supersede
ORCH SHALL accept a HELLO only if `now - ts <= 120 s`, `ts <= now + 120 s` and `inst` is not in
`retired_insts`. A new `inst` for a known handle wins: `gen += 1`, the old `inst` is retired,
its open non-held attempts become `ORPHANED`, and ORCH sends `JOIN_ACK` and `SUPERSEDE`.

#### Scenario: Worker replaced
- **GIVEN** worker W1 gen 1 holds a claimed order
- **WHEN** a new W1 instance joins
- **THEN** the order is `ORPHANED`, the new instance is gen 2, and the old one exits on SUPERSEDE

### Requirement: Orders bound to an instance
Every ORDER SHALL carry `target_inst`, `target_gen` and `halt_epoch`. A worker MUST ignore an
ORDER for another `inst`, and while `JOINING` MUST buffer matching orders in
`pending_join_orders` and promote them on JOIN_ACK.

#### Scenario: Order before JOIN_ACK
- **GIVEN** a worker still `JOINING`
- **WHEN** an ORDER for its `inst` arrives
- **THEN** it is queued only after JOIN_ACK arrives
