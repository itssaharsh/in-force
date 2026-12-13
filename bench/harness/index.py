"""Retrieval shared by every method: the same chunks, embeddings, keyword index and reranker, all run locally."""
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .corpus import Provision

CACHE = Path(__file__).parents[1] / "cache"
EMBED, RERANK = "BAAI/bge-base-en-v1.5", "jinaai/jina-reranker-v1-turbo-en"
QUERY = "Represent this sentence for searching relevant passages: "   # the query prefix the embedding model was trained with
CHUNK = 1500      # characters of text per chunk, so a chunk and its heading fit the embedding model's 512 tokens
CONTEXT = 24_000  # characters of sources per question, the same for every method


@dataclass(frozen=True)
class Chunk:
    key: str                    # the provision it comes from
    name: str                   # "Equality Act 2010, Part 2, section 19A"
    title: str
    versions: tuple[str, ...]   # dates of every version that holds exactly this text
    text: str
    starts: str = ""            # the date it comes into force, when these versions print it before then

    @property
    def head(self) -> str:
        return f"{self.name}: {self.title}" if self.title else self.name

    def render(self) -> str:
        note = f", not yet in force: it applies from {self.starts}" if self.starts else ""
        return f"{self.head}\nIn the version{'s' * (len(self.versions) > 1)} dated {', '.join(self.versions)}{note}\n{self.text}"


def pieces(text: str, size: int = CHUNK) -> list[str]:
    """Cut on line ends, and on spaces inside a line that is longer than a chunk."""
    out, now = [], ""
    for line in text.split("\n"):
        while len(line) > size:
            cut = line.rfind(" ", 0, size)
            cut = cut if cut > 0 else size
            line, rest = line[:cut], line[cut:].strip()
            if now:
                out.append(now)
                now = ""
            out.append(line)
            line = rest
        if now and len(now) + len(line) + 1 > size:
            out.append(now)
            now = ""
        now = f"{now}\n{line}" if now else line
    return out + [now] if now else out


def chunk(provisions: list[Provision], collapse: bool) -> list[Chunk]:
    """One chunk per dated version, or with `collapse` one per distinct text, labelled with all its dates."""
    found: dict[tuple, list[str]] = {}
    for p in provisions:
        for i, text in enumerate(pieces(p.text)):
            same = (p.key, p.name, p.title, text, p.starts) + (() if collapse else (p.version, i))
            found.setdefault(same, []).append(p.version)
    return [Chunk(k[0], k[1], k[2], tuple(sorted(set(v))), k[3], k[4]) for k, v in found.items()]


class Models:
    """The two local models, loaded on first use, with embeddings kept on disk by text."""

    def __init__(self, threads: int | None = None):
        self.threads, self._embed, self._rank = threads or os.cpu_count(), None, None

    def _model(self):
        if self._embed is None:
            from fastembed import TextEmbedding
            self._embed = TextEmbedding(EMBED, threads=self.threads)
        return self._embed

    def embed(self, texts: list[str]) -> np.ndarray:
        path = CACHE / "embeddings.npz"
        if not hasattr(self, "known"):
            saved = np.load(path) if path.exists() else None
            self.known = dict(zip(saved["keys"].tolist(), saved["vectors"])) if saved is not None else {}
        keys = [hashlib.sha256(f"{EMBED}\n{t}".encode()).hexdigest()[:20] for t in texts]
        todo = {k: t for k, t in zip(keys, texts) if k not in self.known}
        order = sorted(todo, key=lambda k: len(todo[k]))     # similar lengths together, so little time goes on padding
        for at in range(0, len(order), 256):
            part = order[at: at + 256]
            for k, v in zip(part, self._model().embed([todo[k] for k in part], batch_size=4)):
                self.known[k] = np.asarray(v, dtype=np.float16)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, keys=np.array(list(self.known)), vectors=np.stack(list(self.known.values())))
            print(f"embedded {at + len(part)} of {len(order)}", flush=True)
        return np.stack([self.known[k] for k in keys]).astype(np.float32)

    def query(self, text: str) -> np.ndarray:
        return np.asarray(next(iter(self._model().embed([QUERY + text]))), dtype=np.float32)

    def rerank(self, question: str, texts: list[str]) -> list[float]:
        if self._rank is None:
            from fastembed.common.model_description import ModelSource
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            if not any(m["model"] == f"{RERANK}-int8" for m in TextCrossEncoder.list_supported_models()):
                TextCrossEncoder.add_custom_model(model=f"{RERANK}-int8", model_file="onnx/model_quantized.onnx", sources=ModelSource(hf=RERANK))
            self._rank = TextCrossEncoder(f"{RERANK}-int8", threads=self.threads)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))      # similar lengths together, so little time goes on padding
        score = dict(zip(order, self._rank.rerank(question, [texts[i] for i in order], batch_size=8)))
        return [score[i] for i in range(len(texts))]


class Index:
    def __init__(self, chunks: list[Chunk], models: Models, keywords: bool = True):
        import bm25s
        self.chunks, self.models, self.bm25s = chunks, models, bm25s
        self.vectors = models.embed([f"{c.head}\n{c.text}" for c in chunks])
        self.bm25 = None
        if keywords:
            self.bm25 = bm25s.BM25()
            self.bm25.index(bm25s.tokenize([f"{c.head}\n{c.text}" for c in chunks], show_progress=False), show_progress=False)

    def nearest(self, question: str, k: int, allowed: np.ndarray | None = None) -> list[int]:
        score = self.vectors @ self.models.query(question)
        if allowed is not None:
            score = np.where(allowed, score, -np.inf)
        return [int(i) for i in np.argsort(-score, kind="stable")[:k] if score[i] > -np.inf]

    def keyword(self, question: str, k: int, allowed: np.ndarray | None = None) -> list[int]:
        score = self.bm25.get_scores(self.bm25s.tokenize(question, return_ids=False, show_progress=False)[0])
        if allowed is not None:
            score = np.where(allowed, score, 0)
        return [int(i) for i in np.argsort(-score, kind="stable")[:k] if score[i] > 0]

    def hybrid(self, question: str, pool: int = 40, allowed: np.ndarray | None = None) -> list[int]:
        """Keyword and embedding rankings fused by reciprocal rank, then ordered by the cross-encoder."""
        fused: dict[int, float] = {}
        for ranking in (self.nearest(question, pool, allowed), self.keyword(question, pool, allowed)):
            for rank, i in enumerate(ranking):
                fused[i] = fused.get(i, 0) + 1 / (60 + rank)
        top = sorted(fused, key=lambda i: (-fused[i], i))[:pool]
        if not top:
            return []
        score = self.models.rerank(question, [f"{self.chunks[i].head}\n{self.chunks[i].text}" for i in top])
        return [i for _, i in sorted(zip(score, top), key=lambda x: (-x[0], x[1]))]


def context(blocks: list[str], limit: int = CONTEXT) -> list[str]:
    """Number the sources in order and stop before the shared limit is passed."""
    out, used = [], 0
    for block in blocks:
        item = f"[{len(out) + 1}] {block}"
        if used + len(item) > limit:
            break
        out.append(item)
        used += len(item) + 2
    return out
