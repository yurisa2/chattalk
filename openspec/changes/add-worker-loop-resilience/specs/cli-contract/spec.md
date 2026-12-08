## ADDED Requirements

### Requirement: Timeout range
`ct next --timeout` and `ct prompt --wait` SHALL accept 1 to 570. A larger value MUST exit 64
with a usage message and MUST NOT be lowered silently.

#### Scenario: Too long
- **WHEN** `ct next --name W --timeout 600` runs
- **THEN** it exits 64 and prints the allowed range

### Requirement: Liveness commands
`ct ping --name W`, `ct leave --name W` and `ct orch-retire W` SHALL exist, have help text for
each flag, and use the exit codes of the table. `ct leave` SHALL make later `ct next` calls for
that handle exit 6 with `LEFT`.

#### Scenario: Leave then next
- **GIVEN** `ct leave --name W` ran
- **WHEN** `ct next --name W` runs
- **THEN** stderr starts with `LEFT` and the exit code is 6
