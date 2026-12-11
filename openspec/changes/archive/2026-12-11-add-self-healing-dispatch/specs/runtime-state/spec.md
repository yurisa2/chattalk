## ADDED Requirements

### Requirement: One name per runtime directory
`ct join` and every worker command SHALL refuse, with exit 6 and a message naming both handles, a
runtime directory whose `worker_state.json` belongs to another handle, or one that contains other
handles' runtime directories (the fleet level). Without `CT_HOME`, `ct` SHALL always use the
per-name directory of `Per-user, per-fleet default location`.

#### Scenario: CT_HOME one level too high
- **GIVEN** `CT_HOME=/tmp/ct-1000/6fcdc80d799d`, which holds `HUANG/` and `QWEN/`
- **WHEN** BIGPICKLE runs `ct join`
- **THEN** it exits 6 saying the directory is a fleet folder, and writes nothing

#### Scenario: Another agent's state
- **GIVEN** a runtime directory whose state belongs to HUANG
- **WHEN** QWEN runs `ct next` there
- **THEN** it exits 6 naming HUANG and QWEN
