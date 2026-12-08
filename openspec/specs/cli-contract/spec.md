# cli-contract Specification

## Purpose

The stable surface of the ct command line: one exit-code table, clear errors, help text and matching docs.

## Requirements

### Requirement: Unique exit codes
Each `ct` exit code SHALL have one meaning: 0 ok, 1 pending, 2 no order or event yet, 3 handoff
uncertain, 4 superseded, 5 join failed, 6 ct error, 7 human line, 8 no active order, 10 say
accepted, 11 say delivery unknown, 12 say rejected, 64 usage, 70 crash, 75 quota.

#### Scenario: Usage error
- **WHEN** `ct mint --poll --stream` runs
- **THEN** it exits 64, not 2

#### Scenario: Bug in ct
- **WHEN** `ct` hits an unexpected exception
- **THEN** it prints `CRASH: <type>: <message>` on stderr and exits 70

#### Scenario: Nothing to finish
- **WHEN** `ct done` runs with no open order
- **THEN** it exits 8

### Requirement: Not joined
A command that needs a joined handle SHALL fail with `NOT_JOINED` on stderr, a hint to run
`ct join`, and exit 6 when no state exists for it. It MUST NOT print a traceback.

#### Scenario: Next before join
- **GIVEN** no `ct join --name W1` ever ran
- **WHEN** `ct next --name W1` runs
- **THEN** stderr starts with `NOT_JOINED` and the exit code is 6

### Requirement: Banner and help
`ct --help` SHALL call the tool "CT1 protocol, release <RELEASE>", never "v1.0". Every
subcommand and every flag MUST have help text.

#### Scenario: Missing help
- **WHEN** a test walks the parser
- **THEN** every subcommand and flag has non-empty help

### Requirement: Docs match the contract
README and SECURITY titles SHALL say "CT1 protocol, release <RELEASE>" instead of "v1.0". The
README SHALL order its sections install, quick start, agents, relays, reference. Kickoff
examples MUST NOT need a repo checkout. `roles/worker.md` lists every exit code. SECURITY gives
the per-user runtime path.

#### Scenario: Reader follows the README
- **WHEN** a new user reads the README top to bottom
- **THEN** install comes first and reference last, and no title says v1.0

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
