# Design

## Decisions

1. **Profiles in one table.** `RELAY_PROFILES = {url: {"poll": bool, "b64": bool}}` with the
   AgentNtfy and ntfy.sh URLs. Lookup is on the server URL after stripping a trailing `/`.
   Unknown URLs get `{"poll": False, "b64": False}` (today's behavior).
2. **Flags.** `--poll`/`--stream` and `--b64`/`--no-b64` are two mutually exclusive pairs on
   `mint`; unset means "use the profile". Only `mint` changes; `join` keeps reading flags from
   the token.
3. **No run-time change.** Transport code is untouched; only the minted token differs.
4. **STREAM_CHUNK.** Unchanged. In poll mode the idle sleep between polls stays 2 s.

## Alternatives

- Keep ntfy.sh as default and print a warning: rejected, the quota fails new users silently
  within an hour.
