.PHONY: dev run test clean

dev:
	pip install -e ".[dev]"
	pre-commit install

run:
	python -m app.run

test:
	pytest

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache
	rm -rf app/io/out/*

format:
	black app/ tests/
	ruff --fix app/ tests/

lint:
	black --check app/ tests/
	ruff app/ tests/