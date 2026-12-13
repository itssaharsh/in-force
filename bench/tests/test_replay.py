import gzip
import json

import pytest

from bench.harness import replay
from bench.harness.llm import Client
from bench.harness.methods import prompt


@pytest.mark.parametrize("edit, passes", [({}, True), ({"answer": "No."}, False), ({"usd": 0.0001}, False), ({"in": 1}, False),
                                          ({"seconds": {"retrieve": 1.0, "plan": 0, "answer": 0.1}}, False)])
def test_an_edited_result_is_caught(tmp_path, monkeypatch, edit, passes):
    sources = ["[1] Section 1 says yes."]
    reply = {"key": Client.key(Client.request(**prompt("Is it?", sources))), "text": "Yes [1].", "in": 900, "out": 40, "usd": 0.002, "seconds": 3.5}
    done = {"id": "Q1", "answer": "Yes [1].", "in": 900, "out": 40, "usd": 0.002, "seconds": {"retrieve": 1.0, "plan": 0, "answer": 3.5}}
    (tmp_path / "runs" / "t").mkdir(parents=True)
    (tmp_path / "llm").mkdir()
    (tmp_path / "questions.jsonl").write_text(json.dumps({"id": "Q1", "question": "Is it?"}))
    twin = {**reply, "text": "Yes, it is [1].", "seconds": 4.0}         # the same question asked twice at once has two replies
    (tmp_path / "llm" / "answer-t.jsonl").write_text(json.dumps(reply) + "\n" + json.dumps(twin))
    (tmp_path / "runs" / "t" / "naive.jsonl").write_text(json.dumps({**done, **edit}))
    with gzip.open(tmp_path / "runs" / "t" / "naive.sources.jsonl.gz", "wt") as f:
        f.write(json.dumps({"id": "Q1", "sources": sources}))
    monkeypatch.setattr(replay, "BENCH", tmp_path)
    monkeypatch.setattr(replay, "SETS", {"t": tmp_path / "questions.jsonl"})
    monkeypatch.setattr(replay, "Client", type("Store", (Client,), {"__init__": lambda self, purpose: Client.__init__(self, purpose, store=tmp_path / "llm")}))
    assert (replay.check("t", "t") == []) is passes
