PREFIX ?= $(HOME)/.local/bin
PYTHON ?= python3
CHECK_HOME ?= /private/tmp/apple-ads-cli-check-home

.PHONY: install-local check

install-local:
	$(PYTHON) -m pip install -e .

check:
	mkdir -p $(CHECK_HOME)
	PYTHONPYCACHEPREFIX=/private/tmp/apple-ads-cli-pycache $(PYTHON) -m compileall apple_ads_cli
	$(PYTHON) -m unittest discover -s tests
	HOME=$(CHECK_HOME) $(PYTHON) -m apple_ads_cli.cli --json doctor
	$(PYTHON) scripts/public_safety_scan.py
