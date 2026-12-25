.PHONY: test check bench selfcheck quality robustness plan verify

# Use the same fail-fast gate on every platform.
check:
	python tools/check.py

test:
	python -m pytest

plan:
	python -m benchmark accept plan

verify:
	python -m benchmark accept verify --run benchmark/luna-low-2026-12-25

quality:
	python tests/quality/check_constraints.py

robustness:
	python -m benchmark accept check

selfcheck:
	python -m benchmark selfcheck

bench:
	python tools/token_benchmark.py --check

# Keep tracked fixtures and historical evidence intact.
.PHONY: clean
clean:
	@echo "No tracked outputs to clean. Generated runs live in results/."
