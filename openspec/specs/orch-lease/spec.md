# orch-lease Specification

## Purpose

TBD - created by archiving change add-orch-lease. Update Purpose after archive.

## Requirements

### Requirement: Lease claim
An ORCH SHALL read the relay for one lease ttl before serving. If it saw no LEASE from another
ORCH instance within the last ttl, it SHALL claim the lease with an epoch one above the highest
it saw and renew it every ttl/3. While it holds the lease it serves as today.

#### Scenario: First ORCH
- **GIVEN** a fleet with no LEASE frames on the relay
- **WHEN** `ct run-orch` starts
- **THEN** after one ttl it publishes `LEASE lease=1` and answers HELLO

### Requirement: Standby
An ORCH that sees a fresh LEASE from another instance SHALL stand by: it MUST NOT answer HELLO,
CONTROL or CHAT, MUST NOT dispatch, and `orch-next`, `orch-order` and `orch-reply` MUST fail
with `LEASE_HELD`. Two claims at the same epoch SHALL be settled by the lower instance id; the
other stands by at once.

#### Scenario: Second user starts an ORCH
- **GIVEN** user A's ORCH holds lease 1
- **WHEN** user B starts `ct run-orch` for the same fleet
- **THEN** B stands by and only A answers `!status`

#### Scenario: Simultaneous claim
- **GIVEN** two ORCHs claim lease 1 in the same second
- **WHEN** each sees the other's LEASE
- **THEN** the one with the lower instance id keeps it and the other stands by

### Requirement: Takeover
A standby SHALL claim the lease when no renewal from the holder arrived for one ttl, with an
epoch one higher, and send OP one ALERT naming the takeover.

#### Scenario: Holder dies
- **GIVEN** A holds lease 1 and B stands by
- **WHEN** A stops and its ttl passes
- **THEN** B claims lease 2 and OP gets one takeover ALERT

### Requirement: Fencing
Every frame an ORCH sends SHALL carry `lease=<epoch>`. Workers and OP SHALL keep the highest
lease seen and MUST ignore ORCH frames with a lower one. A worker that sees a higher lease SHALL
re-join with a fresh HELLO using its current instance id. A frame without `lease` counts as 0
and is accepted only while the highest lease seen is 0.

#### Scenario: Stale ORCH wakes up
- **GIVEN** a worker has seen lease 2
- **WHEN** an ORDER with `lease=1` arrives
- **THEN** the worker ignores it

#### Scenario: Old ORCH, new worker
- **GIVEN** a worker that never saw a lease
- **WHEN** a v1.1 ORCH sends JOIN_ACK without `lease`
- **THEN** the worker accepts it
