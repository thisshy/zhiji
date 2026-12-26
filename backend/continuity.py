"""Longitudinal views grounded in attributed messages. No separate scheduler or model call."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from .common import dump, get, put, records, stamp
from .library import facts, owned, visible
from .thinking import clean_quote, day, digest, normalized, quality, similar

STORY = "feedback:journey:"
LETTER = "feedback:letter:"
MILESTONES = ("起点", "犹豫", "决定", "转折", "结果")
GAP = 60
# Identifiers, names in a grammatical context, quoted projects and concrete goals.
_TERMS = re.compile(
    r"[A-Za-z][A-Za-z0-9][A-Za-z0-9_.+-]{1,35}|[《「“]([^》」”\n]{2,26})[》」”]"
    r"|(?:请教|跟|和|问|找)([\u4e00-\u9fff]{2,3})(?=说|老师|同学|一起|讨论|核对|确认)"
    r"|(?:计划|打算|目标是|想要|决定|我想|准备|参加|申请)([\u4e00-\u9fff]{3,10})"
)
_NOISE = {"codex", "chatgpt", "https", "http", "html", "www", "windows", "python", "github"}
_MARKERS = (
    (
        "结果",
        re.compile(
            r"实测|结果是|我发现|最终|已经(?:完成|交|通过|解决|拿到|确定|验证)|做完了|证实|成功了|失败了"
        ),
    ),
    (
        "转折",
        re.compile(
            r"改用|改成|不再|先不|放弃|取消|暂停|停掉|推迟|换成|改主意|决定不|不做了|后来|删掉|转向"
        ),
    ),
    ("决定", re.compile(r"我决定|就按|选(?:择|第)|定下来|确定用|那就|以后都|按第|只保留|还是用")),
    ("犹豫", re.compile(r"要不要|纠结|还是说|拿不准|担心|值不值|不确定")),
    ("起点", re.compile(r"目标|我想|我希望|打算|计划|准备|想要|我的初衷|希望能|我需要")),
)


def terms(text):
    result = set()
    for m in _TERMS.finditer(text):
        word = (next((g for g in m.groups() if g), None) or m[0]).casefold().rstrip("-.")
        if word not in _NOISE and len(word) >= 2:
            result.add(word)
        if m[3] and len(word) >= 5:
            result.add(word[:4])
    return result


def related_rows(rows, seeds):
    """Promote earlier decisions across threads, with at most two per subject."""
    anchors = set()
    for text in seeds:
        anchors.update(terms(text))
    if not anchors:
        return
    ranked = []
    for row in rows:
        hits = terms(row["text"]) & anchors
        if hits:
            score = len(hits) * 2 + bool(stage(row["text"]))
            ranked.append((score, row, max(hits, key=lambda w: (len(w), w))))
    counts = defaultdict(int)
    for _, row, key in sorted(ranked, key=lambda v: v[0], reverse=True):
        if counts[key] < 2:
            yield row
            counts[key] += 1


def stage(text):
    return next((name for name, pattern in _MARKERS if pattern.search(text)), "")


def recent(db, prefix, threads):
    return sorted(
        (
            item
            for k, item in records(db, "feedback")
            if k.startswith(prefix) and item.get("refs") and visible(item, threads)
        ),
        key=lambda v: v["ts"],
        reverse=True,
    )


def catalogue(db, today, mapping, options):
    """Expose only local ordinal numbers to the model, never persistent identifiers."""
    threads = owned(db)
    arcs = recent(db, STORY, threads) if options.access.feedback else []
    letters = recent(db, LETTER, threads)
    numbers = {v["mid"]: n for n, v in mapping.items()}
    arcs.sort(key=lambda a: not any(r["mid"] in numbers for r in a["refs"]))
    dates = {
        date.fromisoformat(day(r["ts"])) for r in mapping.values() if r.get("role") != "assistant"
    }
    ready = (
        options.letters
        and len(dates) >= 3
        and (max(dates) - min(dates)).days >= GAP
        and (date.fromisoformat(today) - max(dates)).days <= 7
        and all(
            (date.fromisoformat(today) - date.fromisoformat(v["date"])).days >= 21 for v in letters
        )
    )
    return arcs[:8], bool(ready)


def guidelines(arcs, ready):
    index = [[i, a["title"], a["steps"][-1]["text"]] for i, a in enumerate(arcs, 1)]
    return (
        "\n「后来呢」journeys 最多两件。只在同一件事有明确的新进展时写，"
        "旧话题若无新事实就不要再提。topic 是一眼能认出的具体事情。"
        "steps 按时间从早到晚，每步给一个本人原话编号 source，简短说清那时的打算、犹豫、改变或已验证的结果。"
        "务必区分假设、打算和确已完成，不能从沉默推断结局。缺哪一步就跳过，至少两条不同原话。"
        "只把有依据的内容串在一起。延续旧话题时 continuation 填旧话题序号，新话题填 0。"
        "如新事实能检验知己以前的具体判断，opinion 填往期建议的序号（从 1 开始），"
        "revision 用第一人称说清自己错在何处、还坚持什么或为什么要改口。没有可核对的旧判断就填 0 和空串。"
        "\n旧话题只作索引（序号、标题、上次进展），不作事实依据："
        + dump(index)
        + "\nletter 只有在同一件事跨越几个月、至少三个日期的原话能证明一个本人可能没察觉的变化时才写。"
        "选一个极具体的瞬间起笔，用两三段短话写一封私人信，叫对方“你”。"
        "不要罗列任务或夸奖，不写模板开场、落款、人生道理，不布置下一步。"
        "title 用一句朴素的话。paragraphs 每段一条，sources 用三至六个本人原话编号，须有近期的新证据。"
        + ("今天可以留信，也完全可以不写。" if ready else "今天不写信。")
        + "不写时 title 为空串，paragraphs 和 sources 都为空数组。没有进展时 journeys 为空数组。"
    )


def _personal(mapping, n):
    if type(n) is not int:
        return None
    r = mapping.get(n)
    return r if r and r.get("role", "user") == "user" else None


def _new_story(db, item, mapping, prior, arcs, today, device):
    if not isinstance(item, dict):
        return
    title = clean_quote(item.get("topic"), 42)
    num = item.get("continuation", 0)
    if not normalized(title) or type(num) is not int or not 0 <= num <= len(arcs):
        return
    prev = arcs[num - 1] if num else next((a for a in arcs if similar(a["title"], title)), None)
    steps = list(prev["steps"]) if prev else []
    existing = {s["ref"]["mid"] for s in steps}
    updates = []
    linked = False
    parts = item.get("steps")
    if not isinstance(parts, list):
        return
    for part in parts[:6]:
        if not isinstance(part, dict):
            return
        ref = _personal(mapping, part.get("source"))
        text = clean_quote(part.get("text"), 135)
        if not ref or not text or part.get("stage") not in MILESTONES:
            return
        if ref["mid"] in existing:
            linked = True
        else:
            updates.append(dict(stage=part["stage"], text=text, ref=ref))
            existing.add(ref["mid"])
    if not updates or (prev and max(v["ref"]["ts"] for v in updates) <= steps[-1]["ref"]["ts"]):
        return
    topics = {s["ref"]["tid"] for s in steps}
    if prev and not linked and not topics.intersection(v["ref"]["tid"] for v in updates):
        return
    steps.extend(updates)
    steps.sort(key=lambda s: s["ref"]["ts"])
    if len(steps) < 2 or steps[0]["ref"]["ts"] >= steps[-1]["ref"]["ts"]:
        return
    if not any(v["stage"] in ("决定", "转折", "结果") for v in steps[1:]):
        return
    if prev:
        title = prev["title"]
    elif any(
        set(v["ref"]["mid"] for v in steps) <= {r["mid"] for r in arc["refs"]} for arc in arcs
    ):
        return
    # Never lose the original goal, but keep a long-running topic bounded.
    if len(steps) > 20:
        steps = [steps[0], *steps[-19:]]
    key = prev["id"] if prev else STORY + digest(normalized(title) + steps[0]["ref"]["mid"])
    record = dict(
        id=key, title=title, steps=steps, refs=[s["ref"] for s in steps], date=today, ts=stamp()
    )
    # A reconsideration must point to a real, earlier insight and its original evidence.
    n = item.get("opinion", 0)
    revision = clean_quote(item.get("revision"), 240)
    if revision and type(n) is int and 1 <= n <= len(prior["往期建议"]):
        old_key = prior["往期建议"][n - 1]["_key"]
        old = get(db, old_key)
        if (
            old
            and old["ts"] < steps[-1]["ref"]["ts"]
            and {r["tid"] for r in old["refs"]}.intersection(r["tid"] for r in record["refs"])
        ):
            record.update(
                opinion=old_key, earlier=old["lead"], earlierDate=old["date"], revision=revision
            )
            record["refs"] = list({r["mid"]: r for r in record["refs"] + old["refs"]}.values())
    if prev and prev.get("revision") and not record.get("revision"):
        record.update({k: prev[k] for k in ("opinion", "earlier", "earlierDate", "revision")})
        record["refs"] = list({r["mid"]: r for r in record["refs"] + prev["refs"]}.values())
    put(db, key, record, device)


def save(db, result, mapping, prior, arcs, ready, today, device):
    for item in (result.get("journeys") or [])[:2]:
        _new_story(db, item, mapping, prior, arcs, today, device)
    letter = result.get("letter")
    if not ready or not isinstance(letter, dict):
        return
    title = clean_quote(letter.get("title"), 46)
    paragraphs = letter.get("paragraphs")
    numbers = letter.get("sources")
    if not (
        title
        and isinstance(paragraphs, list)
        and 2 <= len(paragraphs) <= 4
        and isinstance(numbers, list)
        and 3 <= len(numbers) <= 6
    ):
        return
    body = [clean_quote(t, 420) for t in paragraphs]
    refs = [_personal(mapping, n) for n in numbers]
    if not all(refs) or not all(body) or sum(map(len, body)) < 64:
        return
    refs.sort(key=lambda v: v["ts"])
    mids = {r["mid"] for r in refs}
    dates = {date.fromisoformat(day(r["ts"])) for r in refs}
    if (
        len(mids) != len(refs)
        or len(dates) < 3
        or (max(dates) - min(dates)).days < GAP
        or (date.fromisoformat(today) - max(dates)).days > 7
    ):
        return
    for old in recent(db, LETTER, owned(db)):
        if (
            similar(title, old["title"])
            or max(r["ts"] for r in old["refs"]) >= refs[-1]["ts"]
            or similar("".join(body), "".join(old["paragraphs"]))
            or len(mids.intersection(r["mid"] for r in old["refs"])) * 2 >= len(mids)
        ):
            return
    key = LETTER + today
    put(
        db,
        key,
        dict(id=key, date=today, title=title, paragraphs=body, refs=refs, ts=stamp()),
        device,
    )


def _anchors(text):
    # Require shared content, not just "I want", "afterwards" or "I decided".
    text = re.sub(
        r"我想|我觉得|我需要|我们|你觉得|这个|那个|现在|之前|打算|我希望|我决定|后来|帮我|已经|一下|还是|怎么|可以|目前|然后|所以|进行|能不能|的时候|继续|最后|是否|先不|开始|之前的|没有",
        " ",
        text,
    )
    terms_found = terms(text)
    for word in re.findall(r"[\u4e00-\u9fff]{3,}", text):
        terms_found.update(word[i : i + 3] for i in range(len(word) - 2))
    return terms_found


def journeys(db, include_history):
    """Backfill directly from quoted milestones. Never infer a result or call a model."""
    threads = owned(db)
    rows = recent(db, STORY, threads)
    if not include_history:
        return rows
    used = {r["tid"] for row in rows for r in row["refs"]}
    grouped = defaultdict(list)
    for msg in facts(db):
        tid = msg["tid"]
        if tid in used or not quality(msg):
            continue
        label = stage(msg["text"])
        if not label:
            continue
        text = clean_quote(msg["text"], 140)
        if label == "结果" and any(q in text for q in ("如果", "假如", "能否", "要是", "？", "?")):
            continue
        if len(text) >= 4:
            ref = dict(mid=msg["id"], tid=tid, ts=msg["ts"], title=threads[tid]["title"])
            grouped[tid].append(dict(stage=label, text=text, ref=ref))
    for tid, items in grouped.items():
        ordered = list(reversed(items))
        first = next((s for s in ordered if s["stage"] in ("起点", "犹豫")), None)
        if not first:
            continue
        start = first["ref"]["ts"]
        anchors = _anchors(threads[tid]["title"]) | _anchors(first["text"])
        tail = [
            s
            for s in ordered
            if s["ref"]["ts"] > start
            and s["stage"] != "起点"
            and anchors.intersection(_anchors(s["text"]))
        ]
        if not tail or day(tail[-1]["ref"]["ts"]) == day(start):
            continue
        steps = [first, *tail[-5:]]
        if not any(s["stage"] in ("决定", "转折", "结果") for s in steps[1:]):
            continue
        rows.append(
            dict(
                id="local:" + digest(tid),
                title=threads[tid]["title"],
                steps=steps,
                refs=[s["ref"] for s in steps],
                local=True,
                ts=steps[-1]["ref"]["ts"],
                date=day(steps[-1]["ref"]["ts"]),
            )
        )
    return sorted(rows, key=lambda a: (not a.get("local"), a["ts"]), reverse=True)
