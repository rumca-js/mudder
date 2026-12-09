POETRY ?= poetry

.PHONY: help install run test

help:
	@echo "Targets:"
	@echo "  install  Install dependencies with Poetry"
	@echo "  run      Start the FastAPI development server"
	@echo "  test     Run the test suite"

install:
	$(POETRY) install

run:
	$(POETRY) run uvicorn src.main:app --reload

reset:
	$(POETRY) run python -m src.main --reset-full

test:
	$(POETRY) run pytest
