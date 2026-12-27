"""Offline Chinese search. Network access is confined to scripts/fetch_model.py."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import threading
import unicodedata
from contextlib import closing
from itertools import batched
from pathlib import Path

MODEL = "bge-small-zh-v1.5"
MODEL_FILES = {
    "model_int8.onnx": (23903394, "b9837c19ce154ff0726d398ee77abbc03a7faf0476c6f93016c84e531be7ebb5"),
    "tokenizer.json": (439125, "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
}
_MAX_TOKENS = 96
_PREFIX = 256
_BATCH = 8


def verified(path: Path) -> bool:
    size, digest = MODEL_FILES[path.name]
    try:
        if path.stat().st_size != size:
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == digest
    except OSError:
        return False


def _prefix(text: str) -> str:
    # Bound work even if a message contains a huge paste or an encoded image.
    text = " ".join(text[:4096].split())[:_PREFIX]
    return unicodedata.normalize("NFKC", text).casefold()


def _enable_vec(db: sqlite3.Connection) -> None:
    import sqlite_vec

    db.enable_load_extension(True)
    try:
        sqlite_vec.load(db)
    finally:
        db.enable_load_extension(False)


class _Encoder:
    def __init__(self, directory: Path):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(
            str(directory / "model_int8.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        if hasattr(self.tokenizer, "compile"):  # tokenizers 1.x
            from tokenizers import Truncation

            self.tokenizer.truncation = Truncation(max_length=_MAX_TOKENS)
            self.tokenizer = self.tokenizer.compile()
        else:
            self.tokenizer.enable_truncation(max_length=_MAX_TOKENS)
        self.np = np
        self.encode(["本地检索"])

    def encode(self, texts: list[str]) -> list[bytes]:
        np = self.np
        tokens = [self.tokenizer.encode(text).ids for text in texts]
        ids = np.zeros((len(tokens), max(map(len, tokens))), dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, row in enumerate(tokens):
            ids[i, : len(row)] = row
            mask[i, : len(row)] = 1
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        states = self.session.run(None, feed)[0]
        vectors = states[:, 0, :]  # BGE uses the CLS token.
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if vectors.shape != (len(tokens), 512) or not np.all(np.isfinite(norms) & (norms > 0)):
            raise ValueError("本地模型输出无效")
        return [row.tobytes() for row in (vectors / norms).astype("<f4")]


def _keywords(db: sqlite3.Connection, query: str, limit: int) -> dict[str, float]:
    # Bound both the number of substring scans and the number of Python rows.
    terms = []
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9_]+", query):
        if "\u3400" <= word[0] <= "\u9fff" and len(word) > 2:
            terms.extend(word[i : i + 2] for i in range(len(word) - 1))
        else:
            terms.append(word)
    parts = [t for t in dict.fromkeys(terms) if t != query][:8]
    score = "1.0 * (instr(prefix, ?) > 0)"
    if parts:
        score += (
            " + 0.35 * (" + " + ".join("(instr(prefix, ?) > 0)" for _ in parts) + f") / {len(parts)}"
        )
    # A single shared bigram in a long query is weak evidence. Keep roughly
    # one third of the terms or let the vector search find a paraphrase.
    rows = db.execute(
        f"SELECT id, {score} AS score FROM docs WHERE score >= 0.12 ORDER BY score DESC, rowid DESC LIMIT ?",
        [query, *parts, limit],
    )
    return dict(rows)


class SearchIndex:
    def __init__(self, path: Path, models: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._directory = Path(models) / MODEL
        self._initialization = threading.Lock()
        self._indexing = threading.Lock()
        self._attempted = False
        self._background = False
        self._encoder = None
        with closing(self._open()) as db:
            db.executescript("""
                -- Fit multiple 2 KiB vectors per page in new indexes.
                PRAGMA page_size=16384;
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, prefix TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS vectors(
                    id TEXT PRIMARY KEY REFERENCES docs(id) ON DELETE CASCADE,
                    embedding BLOB NOT NULL CHECK(length(embedding)=2048)
                );
            """)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        return db

    def _model(self) -> _Encoder | None:
        with self._initialization:
            if not self._attempted:
                self._attempted = True
                if all(verified(self._directory / name) for name in MODEL_FILES):
                    try:
                        with closing(self._open()) as db:
                            _enable_vec(db)
                        self._encoder = _Encoder(self._directory)
                    except Exception:
                        # DLL, optional packages or CPU features may be unavailable.
                        self._encoder = None
            return self._encoder

    def warmup(self):
        """Web requests can use keywords immediately while the model loads."""
        self._background = True
        threading.Thread(target=self._model, name="zhiji-search", daemon=True).start()

    def _available(self):
        return self._encoder if self._background else self._model()

    def has_unembedded(self) -> bool:
        with closing(self._open()) as db:
            return (
                db.execute(
                    "SELECT 1 FROM docs d WHERE NOT EXISTS "
                    "(SELECT 1 FROM vectors v WHERE v.id=d.id) LIMIT 1"
                ).fetchone()
                is not None
            )

    def status(self, *, paused=False) -> dict:
        ready = not paused and self._available() is not None
        with closing(self._open()) as db:
            count, vectors = db.execute(
                "SELECT (SELECT count(*) FROM docs), (SELECT count(*) FROM vectors)"
            ).fetchone()
        return {
            "backend": MODEL if ready else "关键词",
            "count": count,
            "ready": ready,
            "vectors": vectors,
        }

    def index(self, docs: list[dict], *, embed: bool = True, stop=None) -> int:
        """Return the number of changed records, including embedding backfills."""
        incoming = {d["id"]: _prefix(d["text"]) for d in docs if d["id"]}
        if not incoming:
            return 0
        pending = []
        changed = 0
        with self._indexing, closing(self._open()) as db:
            # Publish text first. Never hold a write transaction while running ONNX.
            with db:
                db.execute("BEGIN IMMEDIATE")
                for ids in batched(incoming, 500):
                    marks = ",".join("?" for _ in ids)
                    rows = db.execute(
                        f"SELECT id, prefix, vectors.id IS NOT NULL FROM docs "
                        f"LEFT JOIN vectors USING(id) WHERE docs.id IN ({marks})",
                        ids,
                    )
                    known = {key: (text, embedded) for key, text, embedded in rows}
                    for key in ids:
                        text = incoming[key]
                        old, embedded = known.get(key, ("", False))
                        if old != text:
                            db.execute("DELETE FROM docs WHERE id=?", (key,))
                            if text:
                                db.execute("INSERT INTO docs VALUES (?,?)", (key, text))
                            changed += 1
                        if embed and text and (old != text or not embedded):
                            pending.append((key, text, old == text))
            if stop and stop.is_set():
                return changed
            encoder = self._model() if pending else None
            if encoder:
                # Similar lengths reduce padding. Check the prefix at write time
                # so a concurrent prune can never bring a deleted record back.
                pending.sort(key=lambda row: len(row[1]))
                for batch in batched(pending, _BATCH):
                    if stop and stop.is_set():
                        break
                    try:
                        vectors = encoder.encode([row[1] for row in batch])
                    except Exception:
                        self._encoder = None
                        break
                    with db:
                        db.executemany(
                            "INSERT OR REPLACE INTO vectors SELECT id, ? FROM docs WHERE id=? AND prefix=?",
                            [(v, key, text) for v, (key, text, _) in zip(vectors, batch)],
                        )
                    changed += sum(row[2] for row in batch)
        return changed

    def prune(self, valid_ids: set[str]) -> int:
        """Remove stale IDs, cascading to vectors even if sqlite-vec is absent."""
        with closing(self._open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            removed = [(key,) for (key,) in db.execute("SELECT id FROM docs") if key not in valid_ids]
            db.executemany("DELETE FROM docs WHERE id=?", removed)
            return len(removed)

    def search(self, query: str, limit: int = 10) -> list[str]:
        query = _prefix(query)
        if not query or limit <= 0:
            return []
        encoder = self._available()
        with closing(self._open()) as db:
            candidates = max(30, 3 * limit)
            scores = _keywords(db, query, candidates)
            if encoder and any(c.isalpha() for c in query):
                try:
                    _enable_vec(db)
                    vector = encoder.encode([query])[0]
                    rows = db.execute(
                        "SELECT id, vec_distance_L2(embedding, ?) AS dist FROM vectors ORDER BY dist LIMIT ?",
                        (vector, candidates),
                    )
                    for key, distance in rows:
                        cosine = 1.0 - distance * distance / 2
                        if cosine >= 0.48:
                            scores[key] = scores.get(key, 0.0) + cosine
                except Exception:
                    self._encoder = None
        return sorted(scores, key=scores.get, reverse=True)[:limit]
