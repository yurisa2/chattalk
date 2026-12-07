# Contributing

- `bin/ct` stays a single file: Python 3.9+ standard library plus `curl`. No pip
  dependencies at runtime.
- Tests use `pytest` and a local mock relay (`tests/mock_relay.py`); no network.

```bash
python -m pip install pytest
python -m pytest -q
```

- Every behavior change needs a test. A bug fix needs a test that fails without it.
- Keep the wire format (`CT1|...`) backward compatible inside v1.x.
- Never commit tokens, keys or a `.bearer` file.
