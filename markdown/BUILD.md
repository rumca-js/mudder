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
```

## Run Tests

```bash
make test
# or: poetry run pytest
```
