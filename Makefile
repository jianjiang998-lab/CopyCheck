# Local shortcuts for macOS and Linux. Windows commands are in the README.
PYTHON ?= $(shell command -v python3.11 || echo python3)
# Resolve launchers before venv records the interpreter's home directory.
BASE_PY = $(shell "$(PYTHON)" -c 'import os, sys; print(os.path.realpath(sys.executable))')
VENV_PY := .venv/bin/python

.PHONY: help setup run test-core test package check-python check-env

help:
	@echo "make test-core  Test the engine and CLI with Python 3.11+ only"
	@echo "make setup      Create .venv and install desktop and build dependencies"
	@echo "make run        Start the desktop app from source"
	@echo "make test       Run the test suite and offline desktop example"
	@echo "make package    Build and self-test a local desktop package in dist/"

check-python:
	@"$(PYTHON)" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Use Python 3.11+ (set PYTHON=python3.11)")'

setup: check-python
	@test -d .venv || "$(BASE_PY)" -m venv .venv
	@$(VENV_PY) -c 'import sys; sys.exit(0 if sys.prefix != sys.base_prefix else "Expected an isolated .venv")'
	$(VENV_PY) -m pip install -e ".[desktop,build]"

check-env:
	@test -x $(VENV_PY) || { echo "Run make setup first."; exit 1; }

run: check-env
	$(VENV_PY) -m copycheck.gui

test-core: check-python
	"$(PYTHON)" -m unittest discover -s tests -p 'test_engine.py' -v

test: check-env
	$(VENV_PY) -m unittest discover -s tests -v
	$(VENV_PY) desktop.py --self-test

package: check-env
	$(VENV_PY) build_desktop.py
