# stall-watch Specification

## Purpose

TBD - created by archiving change add-stall-watch. Update Purpose after archive.

## Requirements

### Requirement: Stall detection
ORCH SHALL treat an attempt as stalled when it stays `DISPATCHED` longer than the ACK limit
(default 600 s) or stays `CLAIMED` longer than the RESULT limit (default 1800 s). Both limits
MUST be settable per run. Held, terminal and paused-fleet attempts MUST NOT be reported.

#### Scenario: No ACK
- **GIVEN** an order dispatched 11 minutes ago that no worker acknowledged
- **WHEN** `ct watch` runs with the defaults
- **THEN** it reports a `no_ack` stall for that order and worker

#### Scenario: Claimed but silent
- **GIVEN** an order claimed 31 minutes ago with no RESULT or ERROR
- **WHEN** `ct watch` runs with the defaults
- **THEN** it reports a `no_result` stall

#### Scenario: Paused fleet
- **GIVEN** ORCH is paused after `!halt`
- **WHEN** `ct watch` runs
- **THEN** nothing is reported

### Requirement: Report once
Each stall SHALL be reported once per attempt and kind: as a `STALLED` event for ORCH and as
one `ALERT` frame to OP carrying `oid`, `worker`, `kind` and `age`. A stall that is reported
MUST NOT be reported again on later runs, and an attempt that moves on MUST NOT be reported for
the earlier kind.

#### Scenario: Repeated runs
- **GIVEN** a `no_ack` stall was already reported
- **WHEN** `ct watch` runs again
- **THEN** no second ALERT is sent

#### Scenario: Recovers then stalls again
- **GIVEN** a `no_ack` stall was reported and the worker then ACKs
- **WHEN** it stays `CLAIMED` past the RESULT limit
- **THEN** one `no_result` stall is reported

### Requirement: Silent and stuck stall kinds
The stall check SHALL also report `kind=silent` and `kind=stuck` as specified in
`worker-liveness`, once per (worker, inst) silent period, and SHALL run inside `ct orch-next`
as well as `ct watch`.

#### Scenario: Watch reports a silent worker
- **GIVEN** CODEX, armed with hb 600, sent nothing for 30 minutes
- **WHEN** `ct watch` runs
- **THEN** it reports one `STALLED kind=silent worker=CODEX`

#### Scenario: Patrol ORCH gets it
- **GIVEN** a patrol ORCH that only runs `ct orch-next --timeout 60`
- **WHEN** a worker has been silent past its threshold
- **THEN** `ct orch-next` returns a `STALLED` event for it without `ct watch`

#### Scenario: Long order
- **GIVEN** QWEN ACKed an order 40 minutes ago and sent no other frame
- **WHEN** the check runs
- **THEN** no `silent` is reported for QWEN
