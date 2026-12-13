"""One metered Claude client for every model call in the benchmark and the product.

Each reply is stored with its tokens, cost and time, so `make eval` can replay the recorded run without a key,
and a crashed run resumes from what it already has. A hard cap stops all calls once the money is spent.
"""
import hashlib
import json
import os
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parents[2]
STORE = Path(os.environ.get("LLM_STORE", ROOT / "bench" / "runs" / "llm"))
CAP_USD = 20.0
# USD per million tokens (input, output), Anthropic list price, prompts up to 100K tokens.
PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00), "claude-opus-5-5": (4.00, 20.00)}


class OverBudget(RuntimeError):
    pass


class Replay(RuntimeError):
    """A reply is not in the recorded run and there is no key to ask for a new one."""


def api_key() -> str | None:
    env = ROOT / ".env"
    if "ANTHROPIC_API_KEY" not in os.environ and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("ANTHROPIC_API_KEY")


def cost(model: str, tokens_in: int, tokens_out: int, batch: bool = False) -> float:
    a, b = PRICE[model]
    return (tokens_in * a + tokens_out * b) / 1e6 * (0.5 if batch else 1)


class Client:
    def __init__(self, purpose: str, store: Path = STORE, cap: float = CAP_USD):
        self.path, self.store, self.cap = store / f"{purpose}.jsonl", store, cap
        self.lock, self.seen, self.sdk = threading.Lock(), {}, None
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                self.seen[row["key"]] = row
        self.spent = sum(json.loads(x)["usd"] for f in store.glob("*.jsonl") for x in f.read_text(encoding="utf-8").splitlines())

    @staticmethod
    def request(model: str, system: str, user: str, schema: dict | None = None, effort: str | None = "low", max_tokens: int = 4000) -> dict:
        """The exact request body. `effort=None` turns thinking off."""
        body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}
        config = {"format": {"type": "json_schema", "schema": schema}} if schema else {}
        if effort:
            config["effort"] = effort
        else:
            body["thinking"] = {"type": "disabled"}
        if config:
            body["output_config"] = config
        return body

    @staticmethod
    def key(body: dict) -> str:
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24]

    def save(self, row: dict) -> dict:
        with self.lock:
            self.store.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.seen[row["key"]] = row
            self.spent += row["usd"]
        return row

    def row(self, key: str, message, seconds: float | None, batch: bool = False) -> dict:
        u = message.usage
        return {"key": key, "model": message.model, "text": "".join(b.text for b in message.content if b.type == "text"),
                "stop": message.stop_reason, "in": u.input_tokens, "out": u.output_tokens,
                "usd": cost(message.model, u.input_tokens, u.output_tokens, batch), "seconds": seconds}

    def ask(self, **kw) -> dict:
        body = self.request(**kw)
        key = self.key(body)
        if key in self.seen:
            return self.seen[key]
        if self.spent >= self.cap:
            raise OverBudget(f"spent ${self.spent:.2f} of ${self.cap:.2f}")
        with self.lock:
            if self.sdk is None:
                import anthropic
                if not api_key():
                    raise Replay(f"{self.path.name} has no reply for {key} and ANTHROPIC_API_KEY is not set")
                self.sdk = anthropic.Anthropic(api_key=api_key(), max_retries=8, timeout=180)
        start = time.perf_counter()
        message = self.sdk.messages.create(**body)
        return self.save(self.row(key, message, round(time.perf_counter() - start, 3)))

    def ask_many(self, requests: list[dict], poll: int = 20) -> list[dict]:
        """The same calls through the Message Batches API at half price, for work nobody is waiting on."""
        bodies = [self.request(**kw) for kw in requests]
        todo = {k: b for b in bodies if (k := self.key(b)) not in self.seen}
        if todo:
            if self.spent >= self.cap:
                raise OverBudget(f"spent ${self.spent:.2f} of ${self.cap:.2f}")
            if not api_key():
                raise Replay(f"{self.path.name} lacks {len(todo)} replies and ANTHROPIC_API_KEY is not set")
            import anthropic
            sdk = anthropic.Anthropic(api_key=api_key(), max_retries=8)
            batch = sdk.messages.batches.create(requests=[{"custom_id": k, "params": b} for k, b in todo.items()])
            print(f"batch {batch.id}: {len(todo)} requests", flush=True)
            while sdk.messages.batches.retrieve(batch.id).processing_status != "ended":
                time.sleep(poll)
            for r in sdk.messages.batches.results(batch.id):
                if r.result.type == "succeeded":
                    self.save(self.row(r.custom_id, r.result.message, None, batch=True))
                else:
                    print("batch item failed:", r.custom_id, r.result.type, flush=True)
        return [self.seen.get(self.key(b)) for b in bodies]
