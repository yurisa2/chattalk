## ADDED Requirements

### Requirement: Prompt avoids retyping the token
`ct prompt --token-file <path>` SHALL print a worker prompt that saves the token once with one
short command (`printf '%s' '<token>' > .ct-token`), then joins with
`./ct join --name <NAME> --token-file .ct-token`, and names the expected fleet id. Plain
`ct prompt --token T` stays as today plus the fleet id line.

#### Scenario: Prompt with token file
- **WHEN** a user runs `ct prompt --name BIGPICKLE --token-file fleet.tok`
- **THEN** the join line uses `--token-file .ct-token` and the prompt says "expected fleet <id>"
