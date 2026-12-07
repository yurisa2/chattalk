## ADDED Requirements

### Requirement: Shared install
`ct --version` SHALL print the CT1 protocol version and the file's release version. The install
line that `ct prompt` prints and the docs show SHALL download to a temp file in the target
directory and rename it into place only after the download succeeds, so concurrent users never
run a partial file. Child processes started by `run-worker` and `run-orch` SHALL get `CT_BIN`,
the absolute path of the running `ct`, so every user calls the same shared file.

#### Scenario: Two users install at once
- **GIVEN** two users run the install line into the same shared directory at the same time
- **WHEN** both finish
- **THEN** the file is complete and runs, and neither saw a partial file

#### Scenario: Version check
- **WHEN** a user runs `ct --version`
- **THEN** it prints the protocol version `CT1` and the release version
