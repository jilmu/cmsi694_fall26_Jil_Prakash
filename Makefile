# Sprint test suite in one command:  make test
# Backend: citation check + pytest (unit, API and end-to-end tests; uses in-memory SQLite, no services needed).
# Frontend: Vitest UI flow tests (form submission -> rendered checklist).
# Commands run from backend/, so the default is the project venv relative to it.
PYTHON ?= $(if $(wildcard backend/.venv/bin/python),.venv/bin/python,python3)

.PHONY: test test-backend test-frontend check-citations test-live

test: check-citations test-backend test-frontend

check-citations:
	cd backend && $(PYTHON) -m scripts.check_citations

test-backend:
	cd backend && $(PYTHON) -m pytest

test-frontend:
	cd frontend && npm test

# Sprint 4 checks against the real model (costs a few cents; needs ANTHROPIC_API_KEY).
test-live:
	cd backend && RUN_LIVE_LLM=1 $(PYTHON) -m pytest tests/test_live_agents.py -v
