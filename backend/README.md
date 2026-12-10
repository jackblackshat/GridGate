# GridGate Backend

FastAPI backend for the GridGate BESS financial platform. See the main [README](../README.md) for full documentation.

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn gridgate.main:app --port 8000
```

API docs: http://localhost:8000/docs
