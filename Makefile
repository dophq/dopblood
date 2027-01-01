# Written for GNU Make 3.81, the version macOS ships.

# After the rest of PATH, so CI and a `blood` you chose yourself win.
BLOOD_PATH := PATH="$$PATH:$$HOME/.blood/bin"

SOURCES := $(filter-out %_tests.blood,$(wildcard src/*.blood)) package.blood package.lock \
	scripts/package.sh LICENSE $(wildcard licenses/*)

.PHONY: help build lint test e2e e2e-real check
# package.sh fails on an archive that is too big, after it has written the binary.
.DELETE_ON_ERROR:

help:
	@echo "make build      Build the binary and its archive in dist/"
	@echo "make lint       Check the code"
	@echo "make test       Run the unit tests"
	@echo "make e2e        Run the end-to-end tests"
	@echo "make e2e-real   Run the tests against a real Dopbase server (needs Docker and dopbase)"
	@echo "make check      Run lint, test and e2e"
	@echo
	@echo "Add T to run some of the tests: make e2e T=test_401"

build:
	rm -rf dist/
	@$(MAKE) --no-print-directory dist/dopblood

dist/dopblood: $(SOURCES)
	$(BLOOD_PATH) scripts/package.sh

lint:
	$(BLOOD_PATH) blood lint

test:
	$(BLOOD_PATH) blood test $(if $(T),-k "$(T)")

e2e: dist/dopblood
	python3 e2e/run.py $(if $(T),"$(T)")

e2e-real: dist/dopblood
	python3 e2e/real_server.py $(if $(T),-k "$(T)")

check: lint test e2e
