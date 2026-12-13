.PHONY: install test test-builtin lint evaluate serve extension
install:
	pip install -e ".[dev]"
test:
	pytest
test-builtin:
	SPEAKMI_QUANTUM_CLAIM_BACKEND=builtin pytest
lint:
	ruff check src tests benchmarks
evaluate:
	python benchmarks/run_benchmark.py
serve:
	speakmi-quantum serve
extension:
	cd extension && zip -r ../speakmi-quantum-extension.xpi . -x "*.DS_Store"
