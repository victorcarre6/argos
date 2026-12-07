# Points d'entrée des tests ; PYTHON surchargeable (ex. PYTHON=python3.12).
PYTHON ?= python

.PHONY: test tnr tnr-refs

test:  ## tests/tdd/, budget 5 s (1,9 s mesurées)
	PYTHONPATH=backend timeout 5 $(PYTHON) -m unittest discover -s tests/tdd

tnr:  ## tests/tnr/ sur data/tnr/, contre les références gelées
	$(PYTHON) -m unittest discover -s tests/tnr

tnr-refs:  ## seule régénération des références de data/tnr/
	$(PYTHON) data/tnr/refs.py
