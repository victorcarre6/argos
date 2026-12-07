# Points d'entrée des tests ; PYTHON surchargeable (ex. PYTHON=python3.12).
PYTHON ?= python

.PHONY: tnr-refs

tnr-refs:  ## seule régénération des références de data/tnr/
	$(PYTHON) data/tnr/refs.py
