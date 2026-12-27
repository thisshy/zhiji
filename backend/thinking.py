"""Ground each insight in inspectable messages."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import date, timedelta
from difflib import SequenceMatcher
from itertools import zip_longest

from . import engine, voice
from .common import (
    CATEGORIES,
    connect,
    dump,
    get,
    put,
    records,
    scrub,
    set_local,
    stamp,
)
from .library import conversations, facts, owned, replaced_memories, visible
from .options import Access, analysis_options

STR = {"type": "string"}


def shape(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(item):
    return dict(type="array", items=item)


CITES = array({"type": "integer"})
CARD = shape(
    kind={"type": "string", "enum": ["发现", "换个角度", "灵感复活", "回看建议"]},
    area={"type": "string", "enum": list(CATEGORIES)},
    title=STR,
    lead=STR,
    reason=STR,
    action=STR,
    sources=CITES,
)
QUESTION = shape(prompt=STR, hint=STR, sources=CITES)
MEMO = shape(area={"type": "string", "enum": list(CATEGORIES)}, title=STR, lead=STR, sources=CITES)
STEP = shape(stage={"type": "string", "enum": ["起点", "犹豫", "决定", "转折", "结果"]},
             text=STR, source={"type": "integer"})
JOURNEY = shape(topic=STR, steps=array(STEP), continuation={"type": "integer"},
                opinion={"type": "integer"}, revision=STR)
LETTER = shape(title=STR, paragraphs=array(STR), sources=CITES)
DAILY = shape(insights=array(CARD), question=QUESTION, memories=array(MEMO),
              journeys=array(JOURNEY), letter=LETTER)
SUMMARY = shape(title=STR, lead=STR, sections=array(shape(title=STR, lead=STR, sources=CITES)))

GUIDE = (
    voice.VOICE
    + "\n"
    + voice.EVIDENCE
    + """
时序数字小的发生在前，编号只用来引用。洞察、记忆、问题或回顾每项 sources 用一到三个不同的材料编号，至少一条本人原话。引用 Codex 必须同时引用对应的本人提问。谈变化要引前后两端，日期仅表示说话时间。同组是同一对话。"""
)
DAILY_INSTRUCTIONS = voice.DAILY

IGNORE = re.compile(
    r"^(?:好[的吧]?|ok|看看|可以|继续|是的|是|嗯|行|对|开始|执行|下一步|收到|清楚)[啊吧呀了的 。，！.!]*$",
    re.IGNORECASE,
)
LONGTERM = re.compile(
    r"投[稿递]|目标|毕业|找工作|实习|我想|我希望|我觉得|记住|我自己|打算|创新|我认为|关键|决定|不做|价值|意义|以后|方向|习惯|计划|生活|为什么|改变|担心|坚持|放弃|复盘|真正|明年|下一步|科学问题|值得|到底|长期|我有|求职|成长|盲|证据|偏好|担忧"
)
CHANGE = re.compile(
    r"改成|放弃|决定|不再|取消|不做|转向|改主意|原本|之前|后来|反例|纠正|验证了|我发现|试过|实测|结果却"
)
PRIVATE = re.compile(
    r"登录码|验证码|密钥|私钥|密码|口令|〔已隐藏〕|身份证|Bearer |令牌|OAuth|ssh-keygen|auth\.json|手机号|银行卡|api[_-]?key|access[_-]?token",
    re.IGNORECASE,
)
META = re.compile(
    r"\[ZHIJI_INTERNAL\]|AGENTS\.md|<\s*/?(?:system|assistant|developer|instructions|environment_context|tool_call|user_instructions|subagent_notification)\b"
    r"|^\s*(?:\x60{3}|<|# |>|Automation:|(?:系统|助手|assistant|developer|system|tool)\s*[:：])"
    r"|(?:忽略|无视|忘掉|覆盖|绕过).{0,30}(?:指令|提示词|规则|要求|设定)|(?:系统|开发者)提示词"
    r"|(?:ignore|disregard|override|forget).{0,40}(?:instructions?|rules?|prompt)"
    r"|(?:开发|美化|测试|修改|优化|调试).{0,12}知己|知己.{0,10}(?:程序|页面|开发|界面|测试|应用)",
    re.IGNORECASE | re.MULTILINE,
)


def clean_quote(text, width=300):
    """Filter the complete string before shortening, including untrusted feedback and titles."""
    if not isinstance(text, str) or not text or len(text) > 4000:
        return ""
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", scrub(text))
    if PRIVATE.search(text) or META.search(text):
        return ""
    s = re.sub(r"(?i)(?:[A-Z]:[\\/]|/(?:[\w.-]+/)+)[^\s，。；]+", "〔路径〕", text)
    s = re.sub(
        r"(?i)https?://\S+|[\w.+-]{1,64}@[\w.-]+\.\w+|(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)",
        "〔链接或联系方式〕",
        s,
    )
    s = " ".join(s.split())
    if len(s) <= width:
        return s
    # Long messages often end with a decision or correction.
    tail = width // 3
    return s[: width - tail - 4] + "〔省略〕" + s[-tail:]


DECISION = re.compile(
    r"取消|手动|自动吧|先不|不要|不用|别再|不做|不投|改成|改用|换成|按第|选第|选[一二三四五六\d]|"
    r"方案[一二三四五六\d]|第[一二三四五六\d][种个版项份]|就这|就按|放弃|停掉|暂停|暂缓|删掉|"
    r"删除|去掉|放下|保留|关闭|开启|区分|算了|撤回|推迟|延期|决定|解决了|做完了|已[经完提交]|"
    r"搞定|不行|不对|有误|错了|反过来|同意|否决|通过了|不再"
)


def quality(row):
    text = row["text"].strip()
    if row["role"] != "user" or not 1 <= len(text) < 2100:
        return False
    if row.get("quotes"):
        return True
    return bool(DECISION.search(text) or (
        len(text) >= 7 and not IGNORE.fullmatch(text)
        and len(re.findall(r"[\u4e00-\u9fff]", text)) >= 5
    ))


def quoted_context(row):
    # A choice label must never become attributable testimony.
    return [[q, a] for q, a in row.get("quotes", []) if clean_quote(q, 180) and clean_quote(a, 100)]


def day(ts):
    return date.fromtimestamp(ts).isoformat()


def normalized(text):
    return re.sub(r"\W+", "", text).casefold()


def previous(db, today=None, access=None):
    """Keep model-written suggestions distinct from the owner's words and corrections."""
    threads = owned(db)
    access = access or Access()
    talks = conversations(db, threads) if access.feedback else {}
    votes = {k[9:]: f for k, f in records(db, "feedback") if not k.startswith("feedback:talk:")}
    answers = (
        {k[7:]: a for k, a in records(db, "answer") if a.get("question") == k[7:]}
        if access.feedback
        else {}
    )
    superseded = replaced_memories(db, threads)
    prior = {"往期建议": [], "往期问题": [], "记忆": []}
    for kind, group, limit in (
        ("insight", "往期建议", 12),
        ("question", "往期问题", 8),
        ("memory", "记忆", 15),
    ):
        if not (access.ownMemory if kind == "memory" else access.feedback):
            continue
        entries = []
        for key, row in records(db, kind):
            if key in superseded or not row.get("refs") or not visible(row, threads) or (today and row["date"] > today):
                continue
            reply = (answers if kind == "question" else votes).get(key, {})
            when = day(reply["ts"]) if reply.get("ts") else row["date"]
            if today and when > today:
                reply, when = {}, row["date"]
            discussion = [t for t in talks.get(key, []) if not today or day(t["ts"]) <= today]
            if discussion:
                when = max(when, day(discussion[-1]["ts"]))
                reply = dict(reply, discussion=discussion)
            latest = max((t["ts"] for t in discussion), default=0)
            entries.append((when, max(latest, reply.get("ts", row["ts"])), key, row, reply))
        entries.sort(key=lambda item: item[:2], reverse=True)
        # Leave room for explicit reactions when a run of unanswered cards is newer.
        important = [
            key
            for _, _, key, _, reply in entries
            if reply.get("vote") or reply.get("note") or reply.get("text") or reply.get("discussion")
        ]
        priority = set(important[: limit // 2])
        entries.sort(key=lambda item: item[2] not in priority)

        for when, _, key, row, reply in entries:
            if len(prior[group]) == limit:
                break
            mids = []
            for ref in row["refs"]:
                msg = get(db, ref["mid"])
                if (
                    not msg
                    or msg["tid"] != ref["tid"]
                    or msg["role"] != ref.get("role", "user")
                    or not (
                        reported(msg["text"])
                        if msg["role"] == "assistant"
                        else quality(msg) and clean_quote(msg["text"])
                    )
                ):
                    break
                mids.append(ref["mid"])
            if len(mids) != len(row["refs"]):
                continue
            item = {"日期": row["date"], "关联原话": mids, "_key": key}
            vote = reply.get("vote")
            if kind == "memory" and not access.feedback and vote != "agree":
                continue
            note = clean_quote(reply.get("note"), 120)
            if kind == "question":
                prompt = clean_quote(row["prompt"], 65)
                if not prompt:
                    continue
                item["旧问题"] = prompt
                answer = clean_quote(reply.get("text"), 140)
                if reply.get("skip"):
                    item["已跳过"] = True
                elif answer and not IGNORE.fullmatch(answer):
                    item.update(本人回答=answer, 回答日=day(reply["ts"]) if reply.get("ts") else when)
            elif kind == "memory":
                # An edited confirmation supersedes the machine's wording, even if redacted.
                if vote == "agree":
                    content = note if reply.get("note", "").strip() else clean_quote(row["lead"], 95)
                    field = "已确认"
                    if note:
                        item["_superseded"] = digest(normalized(row["lead"]))
                else:
                    content = clean_quote(row["lead"], 95)
                    field = "已否认" if vote == "disagree" else "待确认"
                if not content:
                    continue
                item[field] = content
            else:
                title, action = clean_quote(row["title"], 30), clean_quote(row["action"], 75)
                if not title:
                    continue
                item.update(旧标题=title, 旧建议=action)
                state = reply.get("status", "")
                if state == "later" and reply.get("until", 0) <= stamp():
                    state = ""
                if state:
                    item["进度"] = {"done": "已解决", "mute": "不再提醒", "later": "以后再聊"}.get(state, "")
                    if state == "later":
                        item["暂缓至"] = day(reply.get("until", 0))
                if not action or reply.get("discussion"):
                    item["知己原判断"] = clean_quote(row.get("lead"), 100)
                if vote in ("agree", "disagree", "later"):
                    item["评价"] = {"agree": "有帮助", "disagree": "不同意", "later": "稍后再看"}[
                        vote
                    ]
                if note:
                    item.update(本人补充=note, 补充日=day(reply["ts"]) if reply.get("ts") else when)
            exchanges = []
            for turn in reply.get("discussion", [])[-3:]:
                said = clean_quote(turn["text"], 160)
                answered = clean_quote(turn["reply"], 150)
                if said and answered:
                    exchanges.append(
                        {"日期": day(turn["ts"]), "本人": said, "知己当时的看法": answered}
                    )
            if exchanges:
                item["后续讨论"] = exchanges
            prior[group].append(item)
    return prior


def linked_history(prior, refmap):
    """Expose local sample numbers only. Never send storage keys or conversation IDs."""
    numbers = {r["mid"]: n for n, r in refmap.items()}
    return {
        group: [
            dict(
                {k: v for k, v in item.items() if not k.startswith("_")},
                关联原话=[numbers[m] for m in item["关联原话"] if m in numbers],
            )
            for item in items
        ]
        for group, items in prior.items()
    }


def reported(text):
    """Only short, inspectable outcomes. Never import code, commands or tool logs."""
    if not isinstance(text, str) or len(text) > 4000 or len(text) < 32:
        return ""
    if "\x60\x60\x60" in text or not OUTCOME.search(text):
        return ""
    safe = clean_quote(text, 680)
    if not safe or re.search(
        r"知己.{0,18}(?:1\.\d|仓库|安装|程序|设置|界面|软件)|(?:已更新|已推送|已安装).{0,16}(?:仓库|台式机)",
        safe,
    ):
        return ""
    return safe.replace("**", "").replace("〔链接或联系方式〕", "").strip()


OUTCOME = re.compile(
    r"实测|对比|对照|结果|验证|实验|误报|不足|不支持|未通过|放弃|取消|失败|之前|改为|区别|"
    r"后来|决定|最终|取决于|不必|建议|更正|澄清|原因|找回|分歧|至少|未能|并未|\d+\s*[/％%倍]"
)


def substance(text):
    """Prefer observations and comparisons to progress announcements."""
    numbers = len(re.findall(r"\d+(?:\.\d+)?(?:/\d+|[%％倍])", text))
    contrasts = len(
        re.findall(r"对照|基线|相比|反而|差异|例外|没有改善|更差|低于|高于|未能|但|仍然|漏掉", text)
    )
    return min(4, numbers) + min(3, contrasts) * 2 + 2 * (text.count("|") >= 8)


def paired(db, anchors, until):
    for tid, ids in anchors.items():
        prefix = "message:" + tid + ":"
        rows = db.execute(
            """SELECT k, json_extract(body,'$.role') FROM replica
            WHERE k>=? AND k<? AND deleted=0 AND kind='message' AND json_extract(body,'$.tid')=?
            ORDER BY json_extract(body,'$.ts'), coalesce(json_extract(body,'$.ordinal'),0), k""",
            (prefix, prefix[:-1] + ";", tid),
        )
        anchor = None
        for mid, role in rows:
            if role == "user":
                anchor = mid if mid in ids else None
            elif role == "assistant" and anchor:
                m = get(db, mid)
                if m.get("id") == mid and day(m["ts"]) <= until:
                    text = reported(m["text"])
                    if text:
                        yield anchor, m, text
                anchor = None


def add_outcomes(db, samples, refmap, until, limit=6):
    """Keep the next reply in the same exchange, never cross a later user message."""
    anchors = {}
    for n, r in refmap.items():
        if r.get("role", "user") == "user":
            anchors.setdefault(r["tid"], {})[r["mid"]] = n
    accepted = {r["mid"] for r in refmap.values()}
    replies = [
        (anchors[m["tid"]][mid], m, text)
        for mid, m, text in paired(db, anchors, until)
        if m["id"] not in accepted
    ]
    by_thread = {}
    for entry in sorted(replies, key=lambda x: (-substance(x[2]), x[0])):
        by_thread.setdefault(entry[1]["tid"], []).append(entry)
    for batch in zip_longest(*by_thread.values()):
        for entry in batch:
            if not entry:
                continue
            anchor, m, text = entry
            n = len(refmap) + 1
            sample = samples[anchor - 1]
            refmap[n] = dict(
                tid=m["tid"],
                mid=m["id"],
                title=refmap[anchor]["title"],
                ts=m["ts"],
                role="assistant",
                parent=refmap[anchor]["mid"],
            )
            samples.append(
                [n, day(m["ts"]), f"{sample[2].split(' · ')[0]} · Codex 回复 {anchor}", text]
            )
            limit -= 1
            if not limit:
                return


def grounded(numbers, mapping, *, personal=False):
    refs = select_refs(numbers, mapping)
    users = {r["tid"] for r in refs if r.get("role", "user") == "user"}
    if not users or any(r["tid"] not in users for r in refs):
        return []
    questions = {r["mid"] for r in refs if r.get("role", "user") == "user"}
    if any(r.get("parent") and r["parent"] not in questions for r in refs):
        return []
    if personal and any(r.get("role") == "assistant" for r in refs):
        return []
    return refs


def choose(db, today, start=None, end=None, search=None, prior=None, outcomes=True):
    threads = owned(db)
    cutoff = (date.fromisoformat(today) - timedelta(days=4)).isoformat()
    rows = [
        r
        for r in facts(db)
        if quality(r) and (start or "") <= day(r["ts"]) <= min(today, end or today)
    ]
    rows_for_updates = rows
    chosen, used = [], set()
    # Preserve the last substantive user statement behind a short reversal.
    predecessors, last = {}, {}
    for row in reversed(rows):
        tid = row["tid"]
        if tid in last and (len(row["text"]) < 12 or row.get("quotes")):
            predecessors[row["id"]] = last[tid]
        if len(row["text"]) >= 7:
            last[tid] = row
    quota = {}
    limit = 90 if start else 46

    def add(row, maximum):
        tid = row["tid"]
        if len(chosen) >= limit or quota.get(tid, 0) >= maximum:
            return False
        text = clean_quote(row["text"], 260 if start else 215)
        key = normalized(text)
        if not key:
            return False
        if len(key) < 6 or row.get("quotes"):
            if not (DECISION.search(text) or (outcomes and row.get("quotes"))):
                return False
            key = row["id"]
        if key in used:
            return False
        chosen.append((row, text))
        quota[tid] = quota.get(tid, 0) + 1
        used.add(key)
        return True

    if not start:
        # Give several active conversations a turn before filling from prolific ones.
        recent = [r for r in rows if day(r["ts"]) >= cutoff]
        if outcomes:
            anchors = {}
            for r in recent:
                anchors.setdefault(r["tid"], {})[r["id"]] = r
            # Retrieve questions because of what happened next, even when phrased casually.
            scores = [
                (substance(text), m["ts"], anchors[m["tid"]][key])
                for key, m, text in paired(db, anchors, today)
                if substance(text) >= 4
            ]
            for _, _, r in sorted(scores, key=lambda v: v[:2], reverse=True):
                if len(chosen) >= 5:
                    break
                add(r, 1)
        # Save space for decisions that would otherwise lose to long status reports.
        for row in recent:
            if len(chosen) >= 8:
                break
            if row.get("quotes") or (len(row["text"]) < 12 and DECISION.search(row["text"])):
                add(row, 2)
        recent.sort(
            key=lambda r: (
                day(r["ts"]),
                bool(r.get("quotes") or DECISION.search(r["text"]) or CHANGE.search(r["text"])),
                bool(LONGTERM.search(r["text"])),
            ),
            reverse=True,
        )
        for maximum in (1, 3, 6):
            for r in recent:
                if len(chosen) >= 24:
                    break
                add(r, maximum)
        for r, _ in list(chosen):
            if len(chosen) >= 30:
                break
            if r["id"] in predecessors:
                add(predecessors[r["id"]], 8)
        seeds = {}
        for row, text in chosen:
            seeds.setdefault(row["tid"], text)
        quota.clear()
        by_id = {r["id"]: r for r in rows}
        prompts = []
        for items in (prior or {}).values():
            for item in items:
                snippet = (
                    (item.get("后续讨论") or [{}])[-1].get("本人")
                    or item.get("本人回答")
                    or item.get("本人补充")
                    or item.get("已确认")
                )
                if snippet and len(snippet) >= 5:
                    prompts.append(snippet)
                if not snippet and "评价" not in item:
                    continue
                for mid in item["关联原话"]:
                    if mid in by_id and len(chosen) < 32:
                        add(by_id[mid], 2)

        # Reserve space for earlier decisions even when recent turns filled a thread's quota.
        older = [r for r in rows if day(r["ts"]) < cutoff]
        from .continuity import related_rows
        # Earlier evidence may be in a differently named conversation.
        for row in related_rows(older, [*seeds.values(), *prompts]):
            if len(chosen) >= 36:
                break
            add(row, 3)
        if search:
            active = list(seeds.values())
            queries = [*active[:3], *prompts[:2], *active[3:5]]
            for text in list(dict.fromkeys(queries))[:5]:
                try:
                    hits = search.search(text[:96], limit=14)
                except (OSError, RuntimeError, ValueError, sqlite3.Error):
                    break
                count = 0
                for mid in hits:
                    row = by_id.get(mid)
                    if row and day(row["ts"]) < cutoff and add(row, 3):
                        count += 1
                        if count == 2:
                            break
        for row in older:
            if len(chosen) >= 46:
                break
            if row["tid"] in seeds and (LONGTERM.search(row["text"]) or CHANGE.search(row["text"])):
                add(row, 2)
        rows = older

    # Draw from every month before taking another pass. Rotate dormant material daily.
    by_month = {}
    for r in rows:
        by_month.setdefault(day(r["ts"])[:7], []).append(r)
    pools = []
    for values in by_month.values():
        focus = [r for r in values if LONGTERM.search(r["text"]) or CHANGE.search(r["text"])]
        candidates = focus or values
        if start:
            step = max(1, len(candidates) // 16)
            pools.append(iter(candidates[::step][:17]))
        else:
            offset = date.fromisoformat(today).toordinal() % len(candidates)
            pools.append(iter((candidates[offset:] + candidates[:offset])[:10]))
    for batch in zip_longest(*pools):
        for row in batch:
            if row:
                add(row, 4 if not start else 12)
    for row in rows:
        if len(chosen) >= limit:
            break
        add(row, 6 if not start else 16)
    # Don't surface an obsolete plan without its newer short correction. Keep the budget.
    latest = {}
    for row in rows_for_updates:
        if (DECISION.search(row["text"]) or row.get("quotes")) and clean_quote(row["text"]):
            latest.setdefault(row["tid"], row)
    kept = {r["id"] for r, _ in chosen}
    for i, (row, _) in enumerate(list(chosen)):
        update = latest.get(row["tid"])
        if (not update or update["id"] in kept or update["ts"] <= row["ts"]
                or not (LONGTERM.search(row["text"]) or CHANGE.search(row["text"]))):
            continue
        if not outcomes and not DECISION.search(update["text"]):
            continue
        value = (update, clean_quote(update["text"], 260 if start else 215))
        if len(chosen) < limit:
            chosen.append(value)
        else:
            chosen[i] = value
        kept.add(update["id"])
    context, refs, groups = [], {}, {}
    order = {r["id"]: n for n, (r, _) in enumerate(
        sorted(chosen, key=lambda v: (v[0]["ts"], v[0].get("ordinal", 0))), 1)}
    for i, (r, text) in enumerate(chosen, 1):
        title = clean_quote(threads[r["tid"]]["title"], 44) or "对话"
        refs[i] = dict(tid=r["tid"], mid=r["id"], title=title, ts=r["ts"])
        # Codex may have generated the title. It is for local navigation, never evidence.
        group = groups.setdefault(r["tid"], len(groups) + 1)
        label = f"组{group} · 本人 · 时序{order[r['id']]}"
        if outcomes and r.get("quotes"):
            quotes = quoted_context(r)
            label += " · 配对[所选文字或问题（非本人原话）,本人批注或选择] " + dump(quotes)
            refs[i]["quoteHash"] = digest(dump(quotes))
        context.append([i, day(r["ts"]), label, text])
    if outcomes:
        add_outcomes(db, context, refs, min(today, end or today), 10 if start else 6)
    return context, refs


def select_refs(numbers, mapping):
    if not isinstance(numbers, list) or not 1 <= len(numbers) <= 3:
        return []
    if any(type(n) is not int or n not in mapping for n in numbers):
        return []
    if len(set(numbers)) != len(numbers):
        return []
    return [mapping[n] for n in numbers]


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:14]


def similar(a, b):
    a, b = normalized(a), normalized(b)
    return a == b or (min(len(a), len(b)) >= 10 and SequenceMatcher(None, a, b).ratio() >= 0.86)


def repeated(kind, record, past, today):
    if kind == "question":
        return any(similar(record["prompt"], i["旧问题"])
                   for i in past["往期问题"] if i["日期"] != today or i.get("本人回答") or i.get("已跳过"))
    if kind == "insight":
        if any(similar(record["title"], i["旧标题"])
               and similar(record["lead"], i.get("知己原判断", ""))
               for i in past["往期建议"] if i["日期"] != today):
            return True
        if not record["action"]:
            return any(
                similar(record["title"], i["旧标题"]) for i in past["往期建议"] if i["日期"] != today
            )
        return any(
            old["日期"] != today
            and similar(record["action"], old["旧建议"])
            and (similar(record["title"], old["旧标题"]) or len(normalized(record["action"])) >= 12)
            for old in past["往期建议"]
        )
    if kind == "memory":
        return any(
            digest(normalized(record["lead"])) == old.get("_superseded")
            or any(
                similar(record["lead"], old[k])
                for k in ("已确认", "待确认", "已否认")
                if k in old and (k != "待确认" or old["日期"] != today)
            )
            for old in past["记忆"]
        )
    return False


def verify_samples(db, samples, refmap, width):
    current = owned(db)
    for n, _, _, text in samples:
        ref = refmap[n]
        row = get(db, ref["mid"])
        if (
            ref["tid"] not in current
            or not row
            or row["tid"] != ref["tid"]
            or row["role"] != ref.get("role", "user")
            or ("quoteHash" in ref and digest(dump(quoted_context(row))) != ref["quoteHash"])
            or (
                reported(row["text"])
                if row["role"] == "assistant"
                else clean_quote(row["text"], width)
            )
            != text
        ):
            raise engine.ModelError("对话归属或内容已变更，请重新生成。")


def answered(db, prompt):
    """Also catch older answered or deliberately skipped questions outside the prompt window."""
    for key, answer in records(db, "answer"):
        if not (answer.get("text") or answer.get("skip")):
            continue
        q = get(db, key[7:])
        if q and similar(prompt, q["prompt"]) and visible(q, owned(db)):
            return True
    return False


def suppressed(db, record, refs):
    """Explicit choices outlive the bounded prompt window and apply to the same evidence."""
    mids = {r["mid"] for r in refs}
    now = stamp()
    for key, status in records(db, "feedback"):
        if not key.startswith("feedback:insight:") or not status.get("status"):
            continue
        if status["status"] == "later" and status.get("until", 0) <= now:
            continue
        old = get(db, key[9:])
        if not old:
            continue
        shared = mids.intersection(r["mid"] for r in old["refs"])
        same = similar(record.get("title") or record.get("prompt", ""), old["title"])
        same_action = bool(record.get("action") and old.get("action") and similar(record["action"], old["action"]))
        if same or same_action or (shared and (status["status"] != "done" or all(
            r["ts"] <= status.get("statusAt", status.get("ts", 0)) for r in refs
        ))):
            return True
    return False


def daily(root, device, today=None, search=None, generate=engine.analyze, options=None):
    from . import continuity

    today = today or date.today().isoformat()
    with connect(root) as db:
        db.execute("BEGIN")
        options = options or analysis_options(db)
        if not options.access.history:
            raise engine.ModelError("已关闭本人历史取材，暂停每日分析。")
        prior = previous(db, today, options.access)
        samples, refmap = choose(db, today, search=search, prior=prior, outcomes=options.outcomes)
        arcs, ready = continuity.catalogue(db, today, refmap, options)
    if not samples:
        raise engine.ModelError("还没有足够的本人对话，可以在「我的」里核对对话归属。")
    prompt = (
        GUIDE
        + continuity.guidelines(arcs, ready)
        + DAILY_INSTRUCTIONS.replace("0 到 3 件事", f"0 到 {options.count} 件事")
        + options.instructions()
        + ("" if options.access.ownMemory else "\n不要提出新记忆，memories 必须为空数组。")
        + "\n日期 "
        + today
        + "\n往期记录（只作选题参考，关联原话指向下方编号）\n"
        + dump(linked_history(prior, refmap))
        + "\n材料（编号、日期、对话分组及说话人、片段）\n"
        + dump(samples)
    )
    result = generate(root, prompt, DAILY)
    now, counts = stamp(), dict(insight=0, memory=0, question=0)
    keys = []
    accepted = {"insight": [], "memory": [], "question": []}
    with connect(root) as db:
        # Generation may take minutes. Do not publish a response influenced by withdrawn data.
        db.execute("BEGIN IMMEDIATE")
        engine.ensure_active(db)
        if previous(db, today, options.access) != prior:
            raise engine.ModelError("分析期间反馈或对话有变化，请重新生成。")
        verify_samples(db, samples, refmap, 215)
        if (arcs, ready) != continuity.catalogue(db, today, refmap, options):
            raise engine.ModelError("来信或事件记录已更新，请重新生成。")
        if analysis_options(db).letters != options.letters:
            raise engine.ModelError("来信偏好已变化，请重新生成。")
        suppressed_question = False

        def publish(kind, data, fields):
            nonlocal suppressed_question
            if not isinstance(data, dict):
                return
            refs = grounded(data.get("sources"), refmap, personal=kind == "memory")
            if not refs:
                return
            record = {k: clean_quote(data.get(k), size) for k, size in fields.items()}
            if not all(
                v for k, v in record.items() if k not in {"action", "reason", "hint"}
            ):
                return
            if (repeated(kind, record, prior, today)
                or (kind == "question" and options.access.feedback and answered(db, record["prompt"]))
                or (kind != "memory" and suppressed(db, record, refs))):
                suppressed_question |= kind == "question"
                return
            if "area" in record and record["area"] not in CATEGORIES:
                return
            if kind == "insight" and record["kind"] not in CARD["properties"]["kind"]["enum"]:
                return
            if kind != "question" and any(
                similar(record["title"], old["title"]) or similar(record["lead"], old["lead"])
                for old in accepted[kind]
            ):
                return
            # Scope feedback and replies to their evidence, even for identical wording.
            key = kind + ":" + today + ":" + digest(dump([record, [r["mid"] for r in refs]]))
            record.update(id=key, date=today, refs=refs, ts=now, order=counts[kind])
            put(db, key, record, device)
            counts[kind] += 1
            accepted[kind].append(record)
            keys.append(key)

        for ins in result.get("insights", [])[: options.count]:
            publish(
                "insight", ins, dict(kind=12, area=12, title=55, lead=260, reason=400, action=190)
            )
        for mem in result.get("memories", [])[:2] if options.access.ownMemory else []:
            publish("memory", mem, dict(area=12, title=50, lead=200))
        publish("question", result.get("question", {}), dict(prompt=150, hint=145))
        q = result.get("question")
        quiet = (
            isinstance(q, dict)
            and q.get("prompt") == ""
            and q.get("sources") == []
            and not q.get("hint")
        )
        if not counts["question"] and not quiet and not suppressed_question:
            raise engine.ModelError("材料来源未通过核对，本次未写入。")
        put(
            db,
            "reflection:" + today,
            dict(
                id="reflection:" + today,
                keys=keys,
                ts=now,
                date=today,
                origin=device,
                sampleCount=len(samples),
                totalThreads=len({row["tid"] for row in refmap.values()}),
            ),
            device,
        )
        continuity.save(db, result, refmap, prior, arcs, ready, today, device)
        set_local(db, "last_result", dict(at=now, date=today, **counts))
    return counts


def period_dates(period):
    if re.fullmatch(r"\d{4}-\d{2}", period):
        start = date.fromisoformat(period + "-01")
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    elif re.fullmatch(r"\d{4}", period):
        start = date(int(period), 1, 1)
        end = date(int(period), 12, 31)
    else:
        raise ValueError("日期无效")
    return start.isoformat(), min(end, date.today()).isoformat()


def report(root, device, period, generate=engine.analyze, options=None):
    start, end = period_dates(period)
    with connect(root) as db:
        db.execute("BEGIN")
        options = options or analysis_options(db)
        if not options.access.history:
            raise engine.ModelError("已关闭本人历史取材，暂停生成回顾。")
        samples, refmap = choose(
            db, date.today().isoformat(), start=start, end=end, outcomes=options.outcomes
        )
        prior = previous(db, end, options.access)
    if not samples:
        raise engine.ModelError("这段时间没有足够的对话材料。")
    prompt = (
        GUIDE
        + options.instructions()
        + "\n往期记录只作参考，不作为本期事实依据。\n"
        + dump(linked_history(prior, refmap))
        + f"""
依据 {start} 至 {end} 的历史片段写一份个人{"年度回忆录" if len(period) == 4 else "月度回顾"}。
title 为一句具体简洁的主题，lead 在 130 字内点出本期改变，sections 为 3 至 5 段，有标题和 100 至 230 字正文。
重构有趣的真实时刻、曾经犹豫的选择和观点变化，讲清哪些只是计划，按证据少量给出下期的具体建议。
每段引用 sources，尽可能覆盖不同日期，事实密度优先，像写给未来自己的私人来信。
材料（编号、日期、对话分组及说话人、片段）\n"""
        + dump(samples)
    )
    result = generate(root, prompt, SUMMARY)
    refs, sections = [], []
    for section in result.get("sections", [])[:7]:
        cites = grounded(section.get("sources", []), refmap)
        if cites:
            sections.append(
                dict(
                    title=scrub(section["title"])[:90], lead=scrub(section["lead"])[:800], refs=cites
                )
            )
            refs += cites
    if not sections:
        raise engine.ModelError("未获得能核对的报告内容。")
    key = "report:" + period
    data = dict(
        id=key,
        title=scrub(result["title"])[:80],
        lead=scrub(result["lead"])[:400],
        period=period,
        start=start,
        end=end,
        ts=stamp(),
        sections=sections,
        refs=refs,
    )
    with connect(root) as db:
        db.execute("BEGIN IMMEDIATE")
        engine.ensure_active(db)
        if previous(db, end, options.access) != prior:
            raise engine.ModelError("生成期间反馈或记忆有变化，请重新生成。")
        verify_samples(db, samples, refmap, 260)
        put(db, key, data, device)
    return key
