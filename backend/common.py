"""Local paths, preferences and the small SQLite record store."""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import sqlite3
import sys
import time
import uuid
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(os.environ.get("ZHIJI_HOME") or (
    Path(sys.executable).resolve().parents[1] if FROZEN else Path(__file__).resolve().parents[2]
))
PORT = 18417
REMOTE = 18418
DEFAULTS = dict(time="09:00", enabled=True, notify=True, name="朋友")
CATEGORIES = ("科研", "学习", "工作", "生活", "成长", "职业", "灵感", "方法", "决策")


def web_dir(root: Path = ROOT) -> Path:
    if FROZEN:
        return Path(sys._MEIPASS) / "web"
    return root / "source" / "web" / "dist"


def atomic(file: Path, value: str):
    file.parent.mkdir(exist_ok=True, parents=True)
    temp = file.with_name(f".{file.name}.{uuid.uuid4().hex[:10]}.tmp")
    try:
        temp.write_text(value, encoding="utf-8")
        os.replace(temp, file)
    finally:
        temp.unlink(missing_ok=True)


def config(root: Path = ROOT):
    cfg = json.loads((root / "config.json").read_text("utf-8-sig"))
    # Optional personal rules stay outside the source tree and the synced database.
    path = root / "profile.json"
    if path.is_file():
        profile = json.loads(path.read_text("utf-8-sig"))
        for key in ("owner_names", "exclude_names", "owner_patterns", "exclude_patterns", "memory_exclusions", "default_name"):
            if key in profile:
                cfg[key] = profile[key]
    research_path = root / "research.json"
    if research_path.is_file():
        research = json.loads(research_path.read_text("utf-8-sig"))
        cfg["research_hosts"] = research.get("hosts", {})
        cfg["paper_topics"] = research.get("topics", "")
    return cfg


def setup(
    root,
    device,
    *,
    mobile_host=None,
    mobile_url=None,
    mobile_peer=None,
    peer_url=None,
    owner_names=None,
    exclude_names=None,
):
    for name in ("app", "data", "memory", "reports", "logs"):
        (root / name).mkdir(parents=True, exist_ok=True)
    previous = config(root) if (root / "config.json").exists() else {}
    current = dict(
        machine=platform.node(),
        device=device,
        db_name="zhiji.db",
        mobile_host=previous.get("mobile_host", "") if mobile_host is None else mobile_host,
        mobile_url=previous.get("mobile_url", "") if mobile_url is None else mobile_url,
        mobile_peer=previous.get("mobile_peer", "") if mobile_peer is None else mobile_peer,
        peer_url=previous.get("peer_url", "") if peer_url is None else peer_url,
        owner_names=previous.get("owner_names", []) if owner_names is None else owner_names,
        exclude_names=previous.get("exclude_names", []) if exclude_names is None else exclude_names,
    )
    atomic(root / "config.json", json.dumps(current, ensure_ascii=False, indent=2))
    return current


def stamp():
    return int(time.time())


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def init_db(root=ROOT):
    (root / "data").mkdir(exist_ok=True, parents=True)
    with connect(root) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS replica(
           k TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL,
           rev INTEGER NOT NULL, origin TEXT NOT NULL, deleted INTEGER NOT NULL,
           seq INTEGER NOT NULL UNIQUE);
        CREATE INDEX IF NOT EXISTS replica_rev ON replica(rev);
        CREATE INDEX IF NOT EXISTS by_kind ON replica(kind, deleted);
        CREATE TABLE IF NOT EXISTS local_threads(
           id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, title TEXT NOT NULL,
           owner TEXT NOT NULL, reason TEXT NOT NULL, updated INTEGER, archived INTEGER);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
        """)


@contextlib.contextmanager
def connect(root: Path = ROOT):
    db = sqlite3.connect(root / "data" / "zhiji.db", timeout=30)
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA busy_timeout=30000")
    try:
        with db:
            yield db
    finally:
        db.close()


def get(db, key, default=None):
    row = db.execute("SELECT body FROM replica WHERE k=? AND deleted=0", (key,)).fetchone()
    return default if not row else json.loads(row[0])


def records(db, kind):
    for k, data in db.execute("SELECT k,body FROM replica WHERE kind=? AND deleted=0", (kind,)):
        yield k, json.loads(data)


KINDS = frozenset(
    {
        "thread",
        "message",
        "insight",
        "feedback",
        "answer",
        "identity",
        "report",
        "memory",
        "preference",
        "reflection",
        "question",
    }
)


def put(db, key, body, device, deleted=False):
    """Write a local record only if its content changed, in the caller's transaction."""
    kind = key.partition(":")[0]
    if kind not in KINDS or not isinstance(body, dict) or not device:
        raise ValueError("无效的本机记录")
    encoded = json.dumps(
        {} if deleted else body,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    )
    # Compute both counters under the SQLite writer lock. Deleted rows retain their versions.
    result = db.execute(
        """INSERT INTO replica(k,kind,body,origin,deleted,rev,seq)
        VALUES (?, ?, ?, ?, ?,
               max(?, (SELECT coalesce(max(rev),0)+1 FROM replica)),
               (SELECT coalesce(max(seq), 0)+1 FROM replica))
        ON CONFLICT(k) DO UPDATE SET
           kind=excluded.kind, body=excluded.body, rev=excluded.rev,
           origin=excluded.origin, deleted=excluded.deleted, seq=excluded.seq
        WHERE (replica.kind,replica.body,replica.deleted)
           <> (excluded.kind,excluded.body,excluded.deleted)""",
        (key, kind, encoded, device, int(deleted), time.time_ns() // 1000),
    )
    return result.rowcount == 1


def local(db, key, default=None):
    entry = db.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
    return json.loads(entry[0]) if entry else default


def set_local(db, key, value):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, dump(value)))


def prefs(db, default_name=None):
    saved = get(db, "preference:main", {})
    if default_name:
        saved.setdefault("name", default_name)
    return {k: saved.get(k, default) for k, default in DEFAULTS.items()}


def device_label(device):
    return {"laptop": "笔记本", "desktop": "台式机"}.get(device, "本机")


_SECRETS = [
    r"(?i)-----BEGIN [^-]{0,25}PRIVATE KEY-----[\s\S]*?(?:-----END [^-]{0,25}PRIVATE KEY-----|$)",
    r"(?i)\b(?:sk-[a-zA-Z0-9_\-]{16,}|gh[pousr]_[a-zA-Z0-9]{20,}|github_pat_\S+|tskey-\S+)",
    r"(?i)(?:bearer\s+|(?:access[_-]?token|refresh[_-]?token|api[_-]?key|password|secret|cookie|密码|密钥|验证码)['\"]?\s*[:=：]\s*['\"]?)[^\s,;，。\"']{4,}",
    r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{8,}",
    r"data:[a-zA-Z0-9/+\-]+;base64,[a-zA-Z0-9+/=\s]{70,}",
    r"(?:https?|socks5)://[^\s/@]{1,80}:[^\s/@]+@",
]
_SCRUB = [re.compile(s) for s in _SECRETS]


def scrub(text):
    text = text.replace("\0", "").encode("utf8", "replace").decode()
    for pattern in _SCRUB:
        text = pattern.sub("〔已隐藏〕", text)
    return text.strip()
