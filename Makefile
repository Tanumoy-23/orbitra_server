.PHONY: install dev run test lint validate-specs

install:
	pip install -e .

dev:
	pip install -e ".[dev]"

run:
	python main.py

test:
	pytest tests/ -v

lint:
	ruff check src/ tests/

validate-specs:
	python -c "\
from src.spec_engine.loader import SpecRegistry; \
from src.spec_engine.validator import validate_all; \
r = SpecRegistry('specs/'); \
r.load_all(); \
validate_all(r._specs); \
print('All specs valid')"
