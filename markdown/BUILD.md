# Build, Run & Test

## Prerequisites

- Python 3.11+
- Poetry

## Setup

```bash
make install
# or: poetry install
```

## Run Server

```bash
make run
# or: poetry run uvicorn src.main:app --reload
# with reset flags:
poetry run python -m src.main --reset       # Reset NPCs, ground items & flags (keep characters)
poetry run python -m src.main --reset-full  # Delete mudder.db and recreate from scratch
```

## Run Tests

```bash
make test
# or: poetry run pytest
```
