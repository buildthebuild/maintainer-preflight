# xAI / Grok API feedback log

Session: 2026-12-22 (local) / 2026-12-23 UTC. Only facts from this session.

## Request shape

Configured in `ai_guidance.py` (not observed on a live wire this session):

- Endpoint: `https://api.x.ai/v1/chat/completions`
- Auth: `Authorization: Bearer` using `XAI_API_KEY`, falling back to `GROK_API_KEY`
- Body: `model`, `temperature` 0.2, `max_tokens` 800, two chat messages
- User content: existing findings JSON plus metadata `{repo_name, file_count, primary_language}`
- Source is **not** uploaded; only the findings list and that metadata block

Live request bytes: not yet observed.

## Model id

Default `grok-4.7`, overridable with `XAI_MODEL`. Live model id returned by the API: not yet observed (no key was used against the real endpoint).

## Temperature

Configured as `0.2`. Live acknowledgement: not yet observed.

## Latency

not yet observed

## Invalid ids returned

Observed **only** in a unit test (`test_mocked_success_filters_ids`): a mocked completion included finding id `ghost`, which is not in the report. `validate_guidance` dropped it and recorded it in `dropped_ids`. Live model behavior: not yet observed.

## Rate-limit behavior

Observed **only** in a unit test (`test_retries_429_then_falls_back`): `_post_chat` raised `HTTPError` 429; the client slept twice (1s then 2s, sleep mocked) and then fell back to the non-AI report with a warning. Live 429/5xx: not yet observed.

## Other

CI and local `python -m unittest -v` ran with no API key. Keyless `--ai-guidance` printed `No XAI_API_KEY or GROK_API_KEY set; skipping AI guidance.` and left the findings JSON unchanged.
