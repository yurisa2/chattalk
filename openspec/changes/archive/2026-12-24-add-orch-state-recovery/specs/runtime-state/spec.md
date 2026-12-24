## ADDED Requirements

### Requirement: Durable ORCH directory
Without `CT_HOME`, the ORCH directory SHALL be `${XDG_STATE_HOME:-$HOME/.local/state}/ct-<uid>/
<fleet>/ORCH`, not under `XDG_RUNTIME_DIR`. When that directory does not exist and the old
`${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/ORCH` does, `ct` SHALL copy its `config.json` and
`fleet.json` into the new one, once, and leave the old one untouched. If no durable base can be
created, `ct` SHALL keep using the old location. Worker and OP directories keep the old location.

#### Scenario: Reboot
- **GIVEN** an ORCH joined with the default location and then the host rebooted, wiping
  `/run/user/<uid>`
- **WHEN** `ct orch-next` runs
- **THEN** it finds `fleet.json` under the state directory and keeps every worker

#### Scenario: Upgrade
- **GIVEN** an ORCH directory under `XDG_RUNTIME_DIR` from release 1.6
- **WHEN** any ORCH command runs on 1.7
- **THEN** `config.json` and `fleet.json` are copied to the durable directory, the old directory
  is unchanged, and the durable one is used from then on
