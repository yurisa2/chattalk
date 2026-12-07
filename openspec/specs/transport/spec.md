# transport Specification

## Purpose

Moves CT1 lines through an ntfy-style relay behind one pluggable adapter.

## Requirements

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

### Requirement: Rate limits
On HTTP 429 with `Retry-After` of 60 seconds or less the client SHALL wait and retry the
same frame with the same id. A longer or missing `Retry-After` MUST end the command with a
non-zero exit and `QUOTA_EXHAUSTED`. Streams SHALL stay open up to 25 seconds to save requests.

#### Scenario: Daily quota
- **WHEN** the relay answers 429 with `Retry-After: 3600`
- **THEN** `ct` exits 75 and prints `QUOTA_EXHAUSTED`

### Requirement: Base64 transport
With base64 mode on, each line SHALL be published as `B64:<urlsafe base64>` and decoded on
read, so relay-side filters never see frame text.

#### Scenario: WAF-filtered relay
- **GIVEN** a relay whose firewall returns 403 for `|cmd=`
- **WHEN** OP sends `!status` with base64 mode on
- **THEN** the frame is accepted and ORCH replies

### Requirement: One publisher per runtime directory
Publishing a queued frame (read head, publish, remove) MUST hold `publish.lock` in the
runtime directory, so two `ct` processes of one handle never publish the same frame twice.

#### Scenario: Two processes flush together
- **GIVEN** two ORCH processes on one runtime directory and a slow relay
- **WHEN** both flush the same queued ORDER
- **THEN** the relay stores that ORDER once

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

### Requirement: Readable publishes
The transport SHALL be able to publish a plain-text line with a title and tags, skipping base64
mode for that line. Titles MUST be a handle and role only (no header injection). A 403 or other
4xx on a readable publish MUST be reported to the caller and MUST NOT be retried as base64.

#### Scenario: Firewall refuses a reply
- **GIVEN** the relay firewall returns 403 for a reply text
- **WHEN** ORCH publishes it
- **THEN** `ct reply --name ORCH` exits 6 with the HTTP code and nothing is retried

### Requirement: Stream metadata
The stream SHALL give each message's relay `time`, `title` and `tags` next to its text, so a
receiver can tell a human line from a signed one. Old signed traffic MUST behave as before.

#### Scenario: Tags survive
- **GIVEN** a message posted with tag `ct-mirror` and title `ORCH (orchestrator)`
- **WHEN** the stream is read
- **THEN** the message carries both
