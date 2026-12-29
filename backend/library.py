"""Ownership, provenance and retrieval. Unknown authors are excluded by default."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import history
from .common import config, connect, get, put, records, scrub, set_local, stamp

def classify(title, messages, profile=None):
    sample = "\n".join(m["text"][:260] for m in messages[:10] if m["role"] == "user")
    # A path inside the current user's home says nothing about authorship.
    text = re.sub(r"(?i)[A-Z]:[\\/]+users[\\/]+[^\\/ \n]+", "", title + "\n" + sample)
    profile = profile or {}

    def matches(names, patterns):
        if any(word and word.casefold() in text.casefold() for word in profile.get(names, [])):
            return True
        return any(rule and re.search(rule, text, re.I) for rule in profile.get(patterns, []))

    # Only explicit local rules can infer authorship. Exclusions always take precedence.
    if matches("exclude_names", "exclude_patterns"):
        return "other", "匹配本机排除规则，已隔离"
    if matches("owner_names", "owner_patterns"):
        return "mine", "匹配本机的本人归属规则"
    return "unknown", "缺少可判断归属的线索"


def effective(db, tid, inferred="mine"):
    return get(db, "identity:" + tid, {}).get("owner", inferred)


def owned(db):
    disallowed = {k[9:] for k, v in records(db, "identity") if v.get("owner") != "mine"}
    return {k[7:]: t for k, t in records(db, "thread") if k[7:] not in disallowed}


def inventory(db):
    ids = {k[9:]: v["owner"] for k, v in records(db, "identity")}
    ts = {k[7:]: t for k, t in records(db, "thread")}
    items = {}
    for tid, title, owner, reason, updated, archived in db.execute(
        "SELECT id,title,owner,reason,updated,archived FROM local_threads"
    ):
        items[tid] = dict(
            id=tid,
            title=title,
            owner=ids.get(tid, "mine" if tid in ts else owner),
            reason="手动指定" if tid in ids else reason,
            updated=updated,
            archived=bool(archived),
            manual=tid in ids,
        )
    for tid, item in ts.items():
        if tid not in items or item["updated"] >= items[tid]["updated"]:
            items[tid] = dict(
                **item,
                owner=ids.get(tid, "mine"),
                reason="手动指定" if tid in ids else items.get(tid, {}).get("reason", "已收录的对话"),
                manual=tid in ids,
            )
    return sorted(items.values(), key=lambda v: v["updated"], reverse=True)


_VALID_MESSAGE = """
    deleted=0
    AND json_extract(body,'$.role') IN ('user','assistant')
    AND json_extract(body,'$.text') <> ''
    AND k=json_extract(body,'$.id')
    AND instr(k,'message:'||json_extract(body,'$.tid')||':')=1
"""
_LOCAL_DAY = "date(json_extract(body,'$.ts'),'unixepoch','localtime')"


def message_page(db, tid, mid, before, after):
    thread = get(db, "thread:" + tid)
    if not thread or effective(db, tid) != "mine":
        return None
    # Sort just the keys. Decode only the requested window of potentially large replies.
    lo = "message:" + tid + ":"
    keys = [
        key
        for (key,) in db.execute(
            f"""SELECT k FROM replica WHERE k>=? AND k<? AND {_VALID_MESSAGE}
            AND json_extract(body,'$.tid')=?
            ORDER BY json_extract(body,'$.ts'), coalesce(json_extract(body,'$.ordinal'),0), k""",
            (lo, lo[:-1] + ";", tid),
        )
    ]
    total = len(keys)
    if not total:
        return None
    if before > 0 or after > 0:
        end = min(before or after + 20, total)
        begin = max(0, end - 20) if before else min(after, total)
    elif mid and mid in keys:
        pos = keys.index(mid)
        begin, end = max(0, pos - 5), min(total, pos + 6)
    else:
        begin, end = max(0, total - 20), total
    return {
        "messages": [get(db, k) for k in keys[begin:end]],
        "thread": thread,
        "total": total,
        "begin": begin,
        "end": end,
    }


def find_in_thread(db, tid, query):
    if not query or effective(db, tid) != "mine" or not get(db, "thread:" + tid):
        return []
    lo = "message:" + tid + ":"
    needle = query.casefold()
    rows = db.execute(
        f"""SELECT k,json_extract(body,'$.text') FROM replica
        WHERE k>=? AND k<? AND {_VALID_MESSAGE} AND json_extract(body,'$.tid')=?
        ORDER BY json_extract(body,'$.ts'),coalesce(json_extract(body,'$.ordinal'),0),k""",
        (lo, lo[:-1] + ";", tid),
    )
    return [key for key, text in rows if needle in text.casefold()]


def _opening(m):
    """Prefer a substantive first question, then a short prompt or a reply."""
    text = m["text"].strip()
    brief = len(text) < 3 or re.fullmatch(
        r"(?:继续|好的?|收到|可以|开始|下一步|ok)[吧了的 ！。!,.，]*", text, re.IGNORECASE
    )
    return (m["role"] != "user", bool(brief), m["ts"], m.get("ordinal", 0))


def _hit(m, threads, pos=0, width=156, **fields):
    text = m["text"]
    start = max(0, pos - 40)
    excerpt = text[start : start + width]
    return dict(
        tid=m["tid"],
        mid=m["id"],
        title=threads[m["tid"]]["title"],
        ts=m["ts"],
        role=m["role"],
        text=("…" if start else "") + excerpt.strip() + ("…" if start + width < len(text) else ""),
        **fields,
    )


def activity(db, day=None):
    threads = owned(db)
    if not threads:
        return {"days": []} if day is None else {"items": []}
    ids = json.dumps(list(threads))
    messages = f"""FROM replica WHERE kind='message' AND {_VALID_MESSAGE}
        AND json_extract(body,'$.tid') IN (SELECT value FROM json_each(?))"""
    if day is None:
        rows = db.execute(
            f"""SELECT {_LOCAL_DAY}, count(*), count(DISTINCT json_extract(body,'$.tid'))
                {messages} GROUP BY 1 ORDER BY 1""",
            (ids,),
        )
        return {"days": [{"date": d, "count": n, "threads": t} for d, n, t in rows if d]}

    openings, counts = {}, Counter()
    for (body,) in db.execute(f"SELECT body {messages} AND {_LOCAL_DAY}=?", (ids, day)):
        m = json.loads(body)
        tid = m["tid"]
        counts[tid] += 1
        if tid not in openings or _opening(m) < _opening(openings[tid]):
            openings[tid] = m
    items = [_hit(m, threads, count=counts[tid]) for tid, m in openings.items()]
    return {"items": sorted(items, key=lambda x: x["ts"], reverse=True)}


def trail(db, term, month="", newest=False, offset=0, size=25):
    """Chronological, literal matches in the owner's own words, never model summaries."""
    threads = owned(db)
    query = term.strip().casefold()
    matches = []
    months = Counter()
    conversations = set()
    if query and threads:
        # Match the indexed compact JSON before decoding thousands of unrelated rows.
        candidate = query if all(c.isascii() or c.upper() == c for c in query) else ""
        needle = json.dumps(candidate, ensure_ascii=False)[1:-1]
        haystack = "lower(body)" if candidate.upper() != candidate else "body"
        for (body,) in db.execute(
            rf"""SELECT body FROM replica WHERE kind='message'
            AND (instr({haystack},?) OR instr(body,'\u') OR ?) AND {_VALID_MESSAGE}
            AND json_extract(body,'$.role')='user'""", (needle, not candidate)
        ):
            m = json.loads(body)
            if m["tid"] not in threads:
                continue
            pos = m["text"].casefold().find(query)
            if pos < 0:
                continue
            key = datetime.fromtimestamp(m["ts"]).strftime("%Y-%m")
            months[key] += 1
            if not month or key == month:
                conversations.add(m["tid"])
                matches.append((m["ts"], m["tid"], m.get("ordinal", 0), m["id"], pos))
    matches.sort(reverse=newest)
    return dict(
        months=dict(sorted(months.items())),
        total=len(matches),
        threads=len(conversations),
        items=[
            _hit(get(db, key), threads, pos, max(184, len(query) + 60), match="text")
            for _, _, _, key, pos in matches[offset : offset + size]
        ],
    )


def discover(db, index, term, role=None, smart=True, limit=14):
    threads = owned(db)
    if not threads or not term.strip() or limit <= 0:
        return []
    query = term.casefold()
    words = query.split() if smart else [query]
    titles = {tid for tid, t in threads.items() if query in t["title"].casefold()}
    # Restrict JSON decoding to possible matches. SQLite lower() covers ASCII only.
    word = max(words, key=len)
    needle = word if all(c.isascii() or c.upper() == c for c in word) else ""
    # Prefilter compact JSON before parsing large replies, retaining Unicode escapes.
    fragment = json.dumps(needle, ensure_ascii=False)[1:-1]
    haystack = "lower(body)" if needle.upper() != needle else "body"
    sql = rf"""SELECT body FROM replica WHERE kind='message'
        AND (instr({haystack},?)>0 OR instr(body,'\u')>0
            OR (? AND json_extract(body,'$.tid') IN (SELECT value FROM json_each(?))))
        AND {_VALID_MESSAGE} AND (? IS NULL OR json_extract(body,'$.role')=?)"""
    best = {}
    for (body,) in db.execute(sql, (fragment, bool(titles), json.dumps(list(titles)), role, role)):
        m = json.loads(body)
        tid = m["tid"]
        if tid not in threads:
            continue
        text = m["text"].casefold()
        pos = text.find(query)
        if pos >= 0:
            match, rank = "text", (0 if tid in titles else 2, -m["ts"], -m.get("ordinal", 0))
        elif tid in titles:
            match, rank = "title", (1, -threads[tid]["updated"], *_opening(m))
        elif len(words) > 1 and all(w in text for w in words):
            pos = text.find(word)
            match, rank = "semantic", (3, -m["ts"])
        else:
            continue
        if tid not in best or rank < best[tid][0]:
            best[tid] = rank, _hit(m, threads, pos, max(156, len(term) + 40), match=match)
    results = [hit for _, hit in sorted(best.values(), key=lambda v: v[0])[:limit]]
    # The auxiliary index contains user prefixes only. It may lag an ownership change.
    if (
        smart
        and role != "assistant"
        and len(results) < limit
        and len(query) >= 2
        and any(c.isalpha() for c in query)
    ):
        seen = set(best)
        for mid in index.search(term, limit * 5):
            row = db.execute(
                f"SELECT body FROM replica WHERE k=? AND {_VALID_MESSAGE}", (mid,)
            ).fetchone()
            if not row:
                continue
            m = json.loads(row[0])
            if m["role"] != "user" or m["tid"] not in threads or m["tid"] in seen:
                continue
            seen.add(m["tid"])
            results.append(_hit(m, threads, match="semantic"))
            if len(results) == limit:
                break
    return results


def replaced_memories(db, threads):
    replaced = {}
    for k, value in records(db, "feedback"):
        if k.startswith("feedback:memory:") and value.get("vote") == "agree" and value.get("replaces"):
            new = get(db, k[9:])
            if new and visible(new, threads):
                replaced[value["replaces"]] = k[9:]
    return replaced


def conversations(db, threads):
    """A turn is an immutable piece of feedback. Independent keys can be merged offline."""
    groups = {}
    for key, value in records(db, "feedback"):
        if not key.startswith("feedback:talk:") or not visible(value, threads):
            continue
        groups.setdefault(value["target"], []).append(value)
    for items in groups.values():
        items.sort(key=lambda x: (x.get("depth", 0), x["ts"], x["id"]))
    return groups


def visible(item, threads):
    return all(ref["tid"] in threads for ref in item.get("refs", []))


def source(db, ref):
    tid = ref["tid"]
    if effective(db, tid) != "mine" or not get(db, "thread:" + tid):
        return None
    msg = get(db, ref["mid"])
    if not msg or msg.get("tid") != tid:
        return None
    return msg


def unpublish(db, tid, device):
    lo = "message:" + tid + ":"
    keys = [
        r[0]
        for r in db.execute(
            "SELECT k FROM replica WHERE k>=? AND k<? AND deleted=0", (lo, lo[:-1] + ";")
        )
    ]
    if get(db, "thread:" + tid):
        put(db, "thread:" + tid, {}, device, True)
    for key in keys:
        put(db, key, {}, device, True)
    removed = set()
    for kind in ("insight", "memory", "question", "report"):
        for key, value in list(records(db, kind)):
            if any(r["tid"] == tid for r in value.get("refs", [])):
                removed.add(key)
                put(db, key, {}, device, True)
                for prefix in ("answer:", "feedback:", "feedback:pin:"):
                    if get(db, prefix + key) is not None:
                        put(db, prefix + key, {}, device, True)
    for key, value in list(records(db, "feedback")):
        if (value.get("target") in removed or value.get("opinion") in removed
                or any(r["tid"] == tid for r in value.get("refs", []))):
            if key.startswith("feedback:desk:"):
                from .workspace import withdraw
                withdraw(db, key, value, device)
            else:
                put(db, key, {}, device, True)
        elif value.get("replaces") in removed:
            put(db, key, {**value, "replaces": ""}, device)
    if removed:
        for key, value in list(records(db, "reflection")):
            if removed.intersection(value["keys"]):
                put(db, key, {**value, "keys": [k for k in value["keys"] if k not in removed]}, device)


def publish(db, item, device):
    tid = item["id"]
    body = {k: item[k] for k in ("id", "archived", "created", "updated")}
    body["title"] = scrub(item["title"])[:150] or "无标题"
    previous = get(db, "thread:" + tid)
    if not previous or previous["updated"] <= body["updated"]:
        put(db, "thread:" + tid, body, device)
    added = 0
    for i, m in enumerate(item["messages"]):
        token = hashlib.sha256(m["id"].encode()).hexdigest()[:32]
        key = f"message:{tid}:{token}"
        text = scrub(m["text"][:128000])
        if not text:
            continue
        content = dict(id=key, tid=tid, role=m["role"], text=text, ts=m["ts"], ordinal=i)
        if m.get("quotes") and m["role"] == "user":
            from .thinking import clean_quote

            quotes = [
                [clean_quote(q, 180), clean_quote(a, 100)] for q, a in m["quotes"][:4]
            ]
            safe = [[q, a] for q, a in quotes if q and a]
            if safe:
                content["quotes"] = safe
        added += bool(put(db, key, content, device))
    return added


class Library:
    def __init__(self, root, device, home=None):
        self.root = root
        self.device = device
        self.home = home or (Path.home() / ".codex")
        self.profile = config(root) if (root / "config.json").exists() else {}
        self.lock = threading.RLock()

    def ingest(self, *, stop=None):
        with self.lock:
            return self._ingest(stop)

    def _ingest(self, stop=None):
        changed = n = 0
        if stop and stop.is_set():
            return
        with connect(self.root) as db:
            known = dict(db.execute("SELECT id,fingerprint FROM local_threads"))
            # Prefer the most recent Codex title and archive status, independent of import time.
            for tid, metadata in owned(db).items():
                local_info = db.execute(
                    "SELECT title,updated,archived FROM local_threads WHERE id=? AND fingerprint<>''",
                    (tid,),
                ).fetchone()
                if local_info and local_info[1] > metadata["updated"]:
                    title, updated, archived = local_info
                    metadata.update(title=title, updated=updated, archived=bool(archived))
                    put(db, "thread:" + tid, metadata, self.device)
            for k, v in list(records(db, "identity")):
                tid = k[9:]
                if v["owner"] != "mine" and get(db, "thread:" + tid):
                    unpublish(db, tid, self.device)
                if v["owner"] == "mine" and not get(db, "thread:" + tid):
                    known.pop(tid, None)
        for item in history.iter_threads(self.home, known):
            if stop and stop.is_set():
                return
            tid = item["id"]
            owner, reason = classify(item["title"], item["messages"], self.profile)
            with connect(self.root) as db:
                db.execute(
                    "INSERT OR REPLACE INTO local_threads VALUES (?,?,?,?,?,?,?)",
                    (
                        tid,
                        item["fingerprint"],
                        scrub(item["title"])[:150],
                        owner,
                        reason,
                        item["updated"],
                        int(item["archived"]),
                    ),
                )
                if effective(db, tid, owner) == "mine":
                    changed += publish(db, item, self.device)
                elif get(db, "thread:" + tid) and not get(db, "identity:" + tid):
                    unpublish(db, tid, self.device)
            n += 1
        with connect(self.root) as db:
            set_local(db, "last_scan", stamp())
        return dict(threads=n, messages=changed)

    def assign(self, ids, owner):
        with self.lock:
            with connect(self.root) as db:
                existing = {item["id"]: item for item in inventory(db)}
                for tid in ids:
                    if tid not in existing:
                        raise ValueError("未找到对话")
                    item = existing[tid]
                    # Keep the label even when Codex no longer has the original thread.
                    db.execute(
                        "INSERT OR IGNORE INTO local_threads VALUES (?,?,?,?,?,?,?)",
                        (
                            tid,
                            "",
                            item["title"],
                            "unknown",
                            "已收录的对话",
                            item["updated"],
                            int(item["archived"]),
                        ),
                    )
                    put(db, "identity:" + tid, {"owner": owner}, self.device)
                    if owner != "mine":
                        unpublish(db, tid, self.device)
            if owner == "mine":
                self._ingest()


def facts(db, limit=0):
    threads = owned(db)
    rows = []
    for k, data in records(db, "message"):
        if data.get("tid") in threads and data.get("role") == "user":
            rows.append(data)
    rows.sort(key=lambda m: (m["ts"], m["ordinal"]), reverse=True)
    return rows[:limit] if limit else rows
