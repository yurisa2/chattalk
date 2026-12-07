## MODIFIED Requirements

### Requirement: Runtime directory checks
The runtime directory SHALL be `CT_HOME` when set, else the default location. `ct` MUST refuse
a directory that is a symlink, not owned by `os.getuid()`, or not mode `0700`, and a
`config.json` that is not a `0600` regular file owned by the user. Every parent directory `ct`
creates MUST be `0700` and owned by the user.

#### Scenario: Loose permissions
- **GIVEN** a runtime directory with mode `0755`
- **WHEN** any `ct` command loads it
- **THEN** it fails without reading the config

## ADDED Requirements

### Requirement: Per-user, per-fleet default location
Without `CT_HOME`, the runtime directory SHALL be
`${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>`. `<uid>` is `os.getuid()`. `<fleet>` is
the first 12 hex characters of SHA-256 over the relay URL and topic.

#### Scenario: Two users, same handle
- **GIVEN** OS users alice and bob both join as `W1` on one machine
- **WHEN** each runs `ct join` without `CT_HOME`
- **THEN** each gets a separate runtime directory under their own uid and neither is refused

#### Scenario: Two fleets, one user
- **GIVEN** one user joins `ORCH` with two tokens that have different topics
- **WHEN** both run without `CT_HOME`
- **THEN** they use two different runtime directories

### Requirement: Legacy location
When the default directory does not exist but `/tmp/ct-<HANDLE>` exists and passes every
runtime directory check, `ct` SHALL use the legacy directory. `ct join` SHALL always create the
default location.

#### Scenario: Existing setup keeps working
- **GIVEN** a user's existing `/tmp/ct-W1` that passes all checks and no new-style directory
- **WHEN** the user runs `ct next --name W1`
- **THEN** the legacy directory is used

### Requirement: No writes outside the runtime directory
`ct` MUST NOT create or change files outside the caller's runtime directory, except a file the
user names on the command line. Header files, logs and run output MUST live inside it.

#### Scenario: Read-only shared install
- **GIVEN** `bin/ct` installed read-only in `/opt/ct/bin`
- **WHEN** any user runs any `ct` command with a bearer
- **THEN** nothing is written under `/opt/ct` or directly under `/tmp`
