# token-format Specification

## Purpose

Keeps the shared token intact: a check on `ct2_` tokens, `ct1_` compatibility, token sources and the fleet id.

## Requirements

### Requirement: Checksummed token
`ct mint` SHALL produce `ct2_<body><check>`: `<body>` is the base64url payload used today and
`<check>` is 8 lowercase base32 characters of the first 5 bytes of SHA-256 over `<body>`. Every
token reader MUST verify the check before decoding and refuse a mismatch with
`TOKEN_DAMAGED: copy the token again` and exit 6, without writing any state.

#### Scenario: One character changed
- **GIVEN** a `ct2_` token with one character changed in the topic part
- **WHEN** a worker runs `ct join --name W1 --token <it>`
- **THEN** it exits 6 with `TOKEN_DAMAGED` and no runtime folder is created

### Requirement: Old tokens keep working
A `ct1_` token SHALL still be accepted. `ct join` with a `ct1_` token SHALL print one stderr line
saying the token has no check and suggesting `ct mint` for a new one.

#### Scenario: Live fleet token
- **GIVEN** the fleet's existing `ct1_` token
- **WHEN** a 1.5 worker joins with it
- **THEN** it joins the same fleet as before and prints the warning

### Requirement: Token sources
`ct join` SHALL take the token from `--token`, `--token-file <path>` or env `CT_TOKEN`, in that
order. Exactly one source MUST be used; giving both `--token` and `--token-file` exits 64.
Leading and trailing whitespace in a file or env value SHALL be ignored.

#### Scenario: Token from a file
- **GIVEN** `.ct-token` holds the token with a trailing newline
- **WHEN** a worker runs `ct join --name W1 --token-file .ct-token`
- **THEN** it joins the same fleet as with `--token`

### Requirement: Fleet id shown
`ct join`, `ct next` JSON, `JOIN_FAILED` output, `ct orch-status` and `ct prompt` SHALL show
the 12-character fleet id (the runtime folder hash of server and topic).

#### Scenario: Compare fleets
- **WHEN** a worker runs `ct join`
- **THEN** its output contains `fleet 6fcdc80d799d` when it matches ORCH's `orch-status` fleet
