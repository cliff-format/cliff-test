.PHONY: test check bench selfcheck robustness plan verify

# Use the same fail-fast gate on every platform.
check:
	python tools/check.py

test:
	python -m pytest

plan:
	python -m benchmark context plan

verify:
	python -m benchmark accept external verify --require-clean

robustness:
	python -m benchmark accept check

selfcheck:
	python -m benchmark selfcheck

bench:
	python -m benchmark accept check

# Keep tracked fixtures and historical evidence intact.
.PHONY: clean
clean:
	@echo "No tracked outputs to clean. Generated runs live in results/."
