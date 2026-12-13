PY := .venv/bin/python
METHODS := naive strong dated period noedges graph
# Read when each line runs, because `make graph` creates it.
TOKEN = $$(cat $(HOME)/hydra/secret/client-token)

.PHONY: data eval test graph eval-live

# Recomputes every number in the README from the recorded runs and writes it back, so `git diff` is empty when they match.
# Needs no key, no database and no GPU.
eval: data
	$(PY) -m bench.harness.replay test
	$(PY) -m bench.harness.score test
	$(PY) -m bench.harness.replay second
	$(PY) -m bench.harness.score second
	$(PY) -m bench.report

# Downloads the benchmark at a pinned revision and stops if its checksum differs.
data: .venv
	$(PY) -m bench.fetch_data

test: data
	$(PY) -m pytest -q bench/tests

# Starts HydraDB in Docker, builds the graph, and checks every dated lookup against the source text.
graph: data
	bash deploy/hydradb.sh
	HYDRADB_TOKEN=$(TOKEN) $(PY) -m inforce.build
	HYDRADB_TOKEN=$(TOKEN) $(PY) -m inforce.check_graph

# Asks every question again with new model calls. Needs ANTHROPIC_API_KEY and `make graph` first.
eval-live: data
	LLM_STORE=bench/runs/live/llm HYDRADB_TOKEN=$(TOKEN) $(PY) -m bench.harness.run test $(METHODS) label=live
	LLM_STORE=bench/runs/live/llm $(PY) -m bench.harness.score test label=live

.venv: requirements.txt
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	touch .venv
