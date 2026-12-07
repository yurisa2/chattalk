## MODIFIED Requirements

### Requirement: Adapter interface
All relay traffic SHALL go through `publish(line)` and `stream(since_cursor)`. The default
relay SHALL be `https://www.sa2.com.br/agentntfy` with a random 24-character topic. `--server`,
`--bearer` (or `CT_BEARER`), `--poll` and `--b64` select others. A minted `ct1_` token MAY
carry the server, topic, key, bearer, poll mode and base64 mode.

#### Scenario: Poll-only relay
- **GIVEN** a token minted with `--poll`
- **WHEN** a client reads
- **THEN** it requests `/<topic>/json?poll=1&since=<cursor>` and never holds a stream open

#### Scenario: Default relay
- **WHEN** a user runs `ct mint` with no flags
- **THEN** the token names `https://www.sa2.com.br/agentntfy` with poll mode and base64 on

## ADDED Requirements

### Requirement: Relay profiles
When minting, `ct` SHALL apply a profile for known relays: the default AgentNtfy URL turns on
poll mode and base64 transport; `https://ntfy.sh` turns both off. Unknown servers turn both
off. `--poll` and `--b64` MUST force the flag on, and `--stream` and `--no-b64` MUST force it
off, whatever the profile says.

#### Scenario: Old behavior on request
- **WHEN** a user runs `ct mint --server https://ntfy.sh`
- **THEN** the token streams and sends plain frames, as in v1.1.0

#### Scenario: Override a profile
- **WHEN** a user runs `ct mint --no-b64`
- **THEN** the token uses AgentNtfy with poll mode on and base64 off

#### Scenario: Existing token
- **GIVEN** a token minted by v1.1.0 for ntfy.sh
- **WHEN** a v1.2 client joins with it
- **THEN** it still uses ntfy.sh with streaming
