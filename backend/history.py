"""Read visible Codex conversations. Never run the CLI or modify its databases."""

import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import ExitStack, closing
from datetime import datetime
from pathlib import Path


def _seconds(value):
    try:
        n = int(value)
        return n // 1000 if n > 10**11 else n
    except (TypeError, ValueError):
        try:
            return int(datetime.fromisoformat(value).timestamp())
        except (TypeError, ValueError, OverflowError, OSError):
            return 0


def _digest(*parts):
    data = json.dumps(parts, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:32]


def _open(stack, home, prefix, table):
    """Use live WAL when available. Avoid creating WAL sidecars on closed databases."""

    def version(p):
        suffix = p.stem.removeprefix(prefix + "_")
        return int(suffix) if suffix.isdigit() else -1

    for p in sorted(home.glob(prefix + "_*.sqlite"), key=version, reverse=True):
        if version(p) < 0 or p.is_symlink():
            continue
        uri = p.as_uri() + "?mode=ro"
        if not Path(str(p) + "-wal").is_file():
            uri += "&immutable=1"
        elif not Path(str(p) + "-shm").is_file():
            continue
        db = stack.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=2)))
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        if _columns(db, table):
            return db
    return None


def _columns(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def _subagent(meta):
    source = meta.get("source")
    if isinstance(source, str) and source.startswith("{"):
        try:
            source = json.loads(source)
        except ValueError:
            return True
    return (
        (isinstance(source, dict) and "subagent" in source)
        or source in ("subagent", "guardian_review")
        or meta.get("thread_source") in ("subagent", "guardian_review")
        or meta.get("agent_path") not in (None, "", "/root")
        or bool(meta.get("agent_nickname") or meta.get("agent_role"))
    )


def _catalog(db):
    if not db:
        return {}, set()
    fields = (
        "id",
        "source",
        "thread_source",
        "agent_path",
        "agent_nickname",
        "agent_role",
        "name",
        "title",
        "created_at",
        "updated_at",
        "updated_at_ms",
        "archived",
    )
    columns = _columns(db, "threads")
    names = ",".join(f for f in fields if f in columns)
    rows = {r["id"]: dict(r) for r in db.execute(f"SELECT {names} FROM threads")}
    excluded = {k for k, v in rows.items() if _subagent(v)}
    if "child_thread_id" in _columns(db, "thread_spawn_edges"):
        excluded.update(r[0] for r in db.execute("SELECT child_thread_id FROM thread_spawn_edges"))
    return rows, excluded


def _revisions(db):
    if not db:
        return {}
    if "items_revision" in _columns(db, "thread_history_projection_state"):
        return {
            r["thread_id"]: dict(r)
            for r in db.execute("SELECT * FROM thread_history_projection_state")
        }
    # Older projections lack the per-thread revision token.
    return {
        r["thread_id"]: dict(r)
        for r in db.execute(
            "SELECT thread_id, count(*) AS n, max(rollout_ordinal) AS last "
            "FROM thread_items GROUP BY thread_id"
        )
    }


def _realtime(db):
    result = defaultdict(list)
    if db and "item_type" in _columns(db, "thread_realtime_items"):
        for r in db.execute(
            "SELECT thread_id, created_at_ms, item_json FROM thread_realtime_items "
            "WHERE item_type='transcript_segment' ORDER BY rollout_ordinal"
        ):
            result[r[0]].append((r[1], r[2]))
    return result


_HEADER = re.compile(
    r"^(?:# AGENTS\.md instructions[^\n]*\s*)?"
    r"<(INSTRUCTIONS|environment_context|current_time_reminder|user_instructions|"
    r"developer_instructions|app-context|collaboration_mode|permissions|skill|"
    r"subagent_notification|turn_aborted|system-reminder|local_image|image)"
    r"(?:\s[^>]*)?>.*?</\1>\s*",
    re.S | re.I,
)
_INTERNAL = "[ZHIJI_INTERNAL]"
_CONTEXT = (
    "# Files mentioned by the user:",
    "# Files pasted by the user:",
    "# Response annotations:",
    "# Selected text:",
    "# Diff comments:",
    "# Context from my IDE setup:",
)
_REQUEST = re.compile(r"^## My request(?: for Codex)?:[ \t]*", re.M)
_DIRECTIVE = re.compile(
    r"^::(?:git-(?:commit|push|stage)|created-thread|browser-complete)\{.*\}\s*$", re.M
)


class _Reply(str):
    """Carry the selected words separately, preserving message text and its stable ID."""

    def __new__(cls, value, quotes):
        item = super().__new__(cls, value)
        item.quotes = quotes
        return item


def _reply(value, quotes):
    return _Reply(value, quotes) if value and quotes else value


def _request(text):
    """Keep user-authored annotations, omitting IDE paths and quoted model responses."""
    parts = _REQUEST.split(text, maxsplit=1)
    context, request = parts[0], parts[-1].strip() if len(parts) == 2 else ""
    if request.startswith((_INTERNAL, "【知己 · ")):
        return _INTERNAL
    notes, quotes = [], []
    if "# Response annotations:" in context or "# Selected text:" in context:
        for line in context.splitlines():
            if not line.startswith(("[{", "{")):
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            for item in data if isinstance(data, list) else [data]:
                if isinstance(item, dict) and isinstance(item.get("annotation"), str):
                    note = item["annotation"].strip()
                    notes.append(note)
                    if note and "# Response annotations:" in context and isinstance(item.get("text"), str):
                        quotes.append((item["text"], note))
    if "# Diff comments:" in context:
        notes.extend(
            note.strip()
            for note in re.findall(r"^Comment:[ \t]*(.*?)(?=\n## |\Z)", context, re.M | re.S)
        )
    return _reply("\n".join(filter(None, [*notes, request])), quotes)


def _clean_user(text):
    text = text.strip()
    while m := _HEADER.match(text):
        text = text[m.end() :]
    if text.startswith(_CONTEXT):
        return _request(text)
    if text.startswith(
        (
            "<heartbeat",
            "<realtime_delegation",
            "<codex_delegation",
            "<subagent_notification",
            "<environment_context",
            "# AGENTS.md instructions",
            "<turn_aborted",
            "<user_shell_command",
            "<recommended_plugins",
            "<external_codex_apps_open_page",
            "<image",
            "</image>",
            "<local_image",
            "</local_image>",
            "<<ImageDisplayed>>",
        )
    ):
        return ""
    if text.startswith("<send_user_message_question_reply"):
        try:
            replies = json.loads(text.partition(">")[2].rpartition("<")[0])
            pairs = [
                (r.get("question"), r["answer"]) for r in replies
                if isinstance(r, dict) and isinstance(r.get("answer"), str)
            ]
            return _reply("\n".join(a for _, a in pairs), [(q, a) for q, a in pairs if isinstance(q, str)])
        except (ValueError, TypeError, AttributeError):
            return ""
    return text


def _content(parts, role):
    if isinstance(parts, str):
        parts = [{"type": "text", "text": parts}]
    chunks = []
    media = False
    for c in parts or []:
        if isinstance(c, dict) and c.get("type") in (
            "image",
            "localImage",
            "local_image",
            "input_image",
        ):
            media = True
        if not isinstance(c, dict) or c.get("type") not in (
            "text",
            "Text",
            "input_text",
            "output_text",
        ):
            continue
        text = c.get("text")
        if not isinstance(text, str):
            continue
        if role == "user":
            media |= text.strip().startswith(_CONTEXT)
            text = _clean_user(text)
            if text.startswith((_INTERNAL, "【知己 · ")):
                return _INTERNAL
        else:
            if text.strip().startswith(("<heartbeat", "<codex_delegation", "<realtime_delegation")):
                continue
            text = _DIRECTIVE.sub("", text.partition("<oai-mem-citation>")[0]).strip()
        if text:
            chunks.append(text)
    # An attachment-only user turn can still have a visible answer.
    if not chunks and not media:
        return None
    return _reply("\n".join(chunks), [q for v in chunks for q in getattr(v, "quotes", [])])


def _items(db, key):
    rows = db.execute(
        "SELECT item_type, created_at_ms, item_json FROM thread_items "
        "WHERE thread_id=? AND item_type IN ('userMessage','agentMessage') "
        "ORDER BY rollout_ordinal",
        (key,),
    )
    for kind, timestamp, raw in rows:
        item = json.loads(raw)
        if kind == "userMessage":
            yield "user", _content(item.get("content"), "user"), _seconds(timestamp)
        elif item.get("phase") in (None, "final_answer"):
            yield "assistant", _content(item.get("text"), "assistant"), _seconds(timestamp)


def _rollouts(home):
    """Only inspect rollout files under the two session roots, never arbitrary DB paths."""
    files = {}
    for directory in ("sessions", "archived_sessions"):
        root = home / directory
        for path in root.rglob("*.jsonl"):
            try:
                if not path.resolve().is_relative_to(home):
                    continue
                stat = path.stat()
                match = re.search(r"([0-9a-fA-F-]{36})$", path.stem)
                if match:
                    key = match[1]
                else:
                    with path.open("rb") as f:
                        first = json.loads(f.readline())
                    key = first["payload"]["id"] if first["type"] == "session_meta" else path.stem
                if key not in files or stat.st_mtime_ns > files[key][2]:
                    files[key] = (
                        path,
                        stat.st_size,
                        stat.st_mtime_ns,
                        directory == "archived_sessions",
                    )
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return files


def _legacy(path, offset=0):
    messages = []
    with path.open("rb") as f:
        f.seek(offset)
        for line in f:
            try:
                event = json.loads(line)
            except ValueError:
                if not line.endswith(b"\n"):
                    break  # a live writer can be appending this record
                continue
            kind, payload = event.get("type"), event.get("payload") or {}
            if kind == "session_meta" and _subagent(payload):
                return []
            typ = payload.get("type")
            if kind == "response_item" and typ == "message":
                role, body = payload.get("role"), payload.get("content")
                metadata = payload.get("internal_chat_message_metadata_passthrough") or {}
                kinds = metadata.get("content_item_kinds") or []
                if role == "user" and kinds and isinstance(body, list) and len(kinds) == len(body):
                    # New logs distinguish actual user input from injected context per part.
                    body = [
                        c
                        for k, c in zip(kinds, body)
                        if k in ("user.text", "user.image", "user.heartbeat")
                    ]
                    if not body:
                        continue
            elif kind == "event_msg" and typ in ("user_message", "agent_message", "task_complete"):
                role = "user" if typ == "user_message" else "assistant"
                body = payload.get("message") or payload.get("last_agent_message")
            elif kind == "event_msg" and typ == "item_completed":
                payload = payload.get("item") or {}
                if payload.get("type") not in ("UserMessage", "AgentMessage"):
                    continue
                role = "user" if payload["type"] == "UserMessage" else "assistant"
                body = payload.get("content")
                kind = typ
            elif kind == "event_msg" and typ == "thread_rolled_back":
                for _ in range(int(payload.get("num_turns", 0))):
                    while messages and messages.pop()[0] != "user":
                        pass
                continue
            else:
                continue
            if role not in ("user", "assistant"):
                continue
            if role == "assistant" and payload.get("phase") not in (None, "final_answer"):
                continue
            text = _content(body, role)
            if not text and role == "assistant":
                continue
            # Some CLI versions emit both event_msg and response_item for the same text.
            if (
                messages
                and messages[-1][:2] == (role, text)
                and (messages[-1][3] != kind or typ == "task_complete")
            ):
                continue
            messages.append((role, text, _seconds(event.get("timestamp")), kind))
    return [m[:3] for m in messages]


def _visible(key, entries, voice, created):
    if any(
        text and text.startswith((_INTERNAL, "【知己 · "))
        for role, text, _ in entries
        if role == "user"
    ):
        return []
    messages = []
    active = False
    for role, text, ts in entries:
        if role == "user":
            active = text is not None
        if active and text:
            messages.append((role, text, ts))
    for ts, raw in voice:
        segment = json.loads(raw)
        role, text = segment.get("role"), segment.get("text")
        if role in ("user", "assistant") and isinstance(text, str) and text.strip():
            text = _content(text, role)
            if role == "user" and text and text.startswith((_INTERNAL, "【知己 · ")):
                return []
            if text:
                messages.append((role, text, _seconds(ts)))
    if voice:
        messages.sort(key=lambda m: m[2])
    result, counts = [], Counter()
    for role, text, ts in messages:
        # Same stable IDs for a JSONL rollout and its projected SQLite representation.
        counts[role, text] += 1
        result.append(
            {
                "id": _digest(key, role, text, counts[role, text]),
                "role": role,
                "text": text,
                "ts": ts or created,
                **({"quotes": text.quotes} if getattr(text, "quotes", None) else {}),
            }
        )
    return result


def iter_threads(home: Path, known: dict[str, str] | None = None) -> Iterator[dict]:
    """Yield changed conversations, including archives. 'known' uses original thread IDs."""
    home = home.resolve()
    known = known or {}
    with ExitStack() as stack:
        state = _open(stack, home, "state", "threads")
        history = _open(stack, home, "thread_history", "thread_items")
        catalog, excluded = _catalog(state)
        revisions = _revisions(history)
        voice = _realtime(history)
        files = _rollouts(home)
        # Orphan database rows can belong to a deleted or internal thread.
        keys = (catalog.keys() & (revisions.keys() | voice.keys()) | files.keys()) - excluded
        for key in sorted(keys):
            meta = catalog.get(key, {})
            rev = revisions.get(key) if meta else None
            path, size, mtime, archived = files.get(key, (None, 0, 0, False))
            archived = bool(meta.get("archived", archived))
            offset = (rev or {}).get("next_rollout_byte_offset") or 0
            tail = path and (not rev or 0 < offset < size)
            fingerprint = _digest(
                3, meta, rev, voice.get(key), archived, (size, mtime) if tail else None
            )
            if known.get(key) == fingerprint:
                continue
            created = _seconds(meta.get("created_at"))
            try:
                entries = list(_items(history, key)) if rev else []
                if tail:
                    entries.extend(_legacy(path, offset))
                messages = _visible(key, entries, voice.get(key, []), created)
            except (OSError, TypeError, ValueError, AttributeError):
                continue  # retry a malformed or disappearing thread on the next pass
            if not messages:
                continue
            title = _clean_user(meta.get("name") or meta.get("title") or "")
            if not title or len(title) > 120 or "\n" in title or title.startswith("<"):
                title = messages[0]["text"].splitlines()[0][:80]
            updated = max(
                _seconds(meta.get("updated_at_ms") or meta.get("updated_at")),
                max(m["ts"] for m in messages),
            )
            yield {
                "id": key,
                "title": title,
                "archived": archived,
                "created": created or messages[0]["ts"],
                "updated": updated,
                "fingerprint": fingerprint,
                "messages": messages,
            }
