# Proposal

## Why

On 2026-12-08 worker BIGPICKLE (opencode) could not join for 23 minutes. Its pasted prompt held
the right 222-character `ct1_` token, but the model retyped it in the `./ct join` call: the first
191 characters matched and the rest differed. The damage fell in the topic. `decode_token`
accepts any well-formed base64, so the join "succeeded" on an empty topic (runtime folder
`f9b6844a94c5` instead of ORCH's `6fcdc80d799d`), HELLO went nowhere, and `ct next` returned
`JOIN_FAILED` again and again. Nothing said why; it was found only by reading opencode's database.
The HMAC key part was intact, so signatures could not catch it.

## What Changes

- **Token checksum (`ct2_` format):** `ct mint` appends 8 characters of check data (base32 of the
  first 5 bytes of SHA-256 of the body). `ct join`, `ct prompt` and every token reader verify it
  and refuse a damaged token with `TOKEN_DAMAGED: copy the token again` (exit 6). `ct1_` tokens
  stay valid, read without a check, and `ct join` prints a one-line warning to remint.
- **Fleet id everywhere:** the 12-character fleet id (already used for the runtime folder) is
  printed by `ct join` (`joined fleet 6fcdc80d799d`), in `JOIN_FAILED` output, in `ct next`
  JSON, in `ct orch-status` and in `ct prompt` output, so a mismatch is visible at a glance.
- **No hand-typing:** `ct join --token-file <path>` and env `CT_TOKEN` read the token without
  the model retyping it. `ct prompt --token-file <path>` writes a prompt that tells the agent to
  save the token with one short command (`printf '%s' '<token>' > .ct-token`) and then run
  `./ct join --name N --token-file .ct-token`. The prompt also names the expected fleet id.
- **JOIN_FAILED says where:** the exit-5 output names the fleet id, relay URL and topic tail,
  and suggests checking the token when no frame from ORCH was ever seen on that topic.

## Out of scope

- Changing the CT1 wire format or the HMAC.
- Shortening the token (it must carry server, topic and key).

## Capabilities

### New Capabilities
- `token-format`: checksummed tokens, compatibility with `ct1_`, token sources.

### Modified Capabilities
- `handle-ownership`: JOIN_FAILED names the fleet; join prints the fleet id.
- `agent-runner`: prompts avoid retyping the token and show the expected fleet id.
