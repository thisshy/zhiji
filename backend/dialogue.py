"""Short, explicit conversations attached to an observation or a saved answer."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from . import engine, thinking, voice
from .common import connect, dump, get, local, put, records, scrub, set_local, stamp
from .library import conversations, owned, replaced_memories, visible
from .options import analysis_options

SCHEMA = thinking.shape(reply=thinking.STR, sources=thinking.CITES)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(max_length=180, pattern=r"^(insight|question):")
    last: str = Field(default="", max_length=100)
    text: str = Field(min_length=1, max_length=4000)
    useAnswer: bool = False


def read(db, request):
    threads = owned(db)
    target = get(db, request.id)
    if not target or not target.get("refs") or not visible(target, threads):
        raise engine.ModelError("这段话的依据已经移出，请重新打开。")
    turns = conversations(db, threads).get(request.id, [])
    if (turns[-1]["id"] if turns else "") != request.last:
        raise engine.ModelError("这段讨论有新回复，请看完再发送。")
    answer = get(db, "answer:" + request.id, {})
    if request.useAnswer and (
        not request.id.startswith("question:")
        or answer.get("skip")
        or answer.get("text") != request.text
        or any(t["text"] == scrub(request.text) for t in turns)
    ):
        raise engine.ModelError("回答已更新或已聊过，请重新打开。")
    if not thinking.clean_quote(request.text, 4000):
        raise engine.ModelError("这段内容可能含有敏感信息或指令，请删去相关部分再发。")
    return target, answer, turns


def related(db, refs):
    """Carry over the owner's corrections in the same discussions, not unrelated profiles."""
    topics = {r["tid"] for r in refs}
    details = []
    replaced = replaced_memories(db, owned(db))
    for key, memo in records(db, "memory"):
        if key in replaced:
            continue
        if not memo.get("refs") or any(r["tid"] not in topics for r in memo["refs"]):
            continue
        feedback = get(db, "feedback:" + key, {})
        if feedback.get("vote") == "agree":
            text = thinking.clean_quote(feedback.get("note") or memo.get("lead"), 140)
            if text:
                details.append((feedback.get("ts", 0), text))
    return [text for _, text in sorted(details, reverse=True)[:5]]


def recent(turns):
    history = []
    for t in turns[-10:]:
        text = thinking.clean_quote(t["text"], 550)
        reply = thinking.clean_quote(t["reply"], 420)
        if text and reply:
            history.append({"当时是": thinking.day(t["ts"]), "本人": text, "知己": reply})
    return history


def context(db, request, options, *, data=None, discussion=None):
    target, answer, turns = data or read(db, request)
    samples, refmap, groups = [], {}, {}
    for ref in target["refs"] if options.access.history else []:
        tid, mid = ref["tid"], ref["mid"]
        row = get(db, mid)
        if not row or row.get("tid") != tid or row.get("id") != mid:
            raise engine.ModelError("所引用的消息已变更，请重新打开。")
        role = row["role"]
        if role == "assistant" and options.outcomes:
            text = thinking.reported(row["text"])
            label = "Codex 当时的说法"
        elif role == "user":
            text = thinking.clean_quote(row["text"], 440)
            label = "本人"
        else:
            continue
        if text:
            n = len(refmap) + 1
            refmap[n] = {**ref, "role": role}
            group = groups.setdefault(tid, len(groups) + 1)
            if role == "user" and options.outcomes and row.get("quotes"):
                label += " · [所选文字（非本人原话）,本人批注] " + dump(thinking.quoted_context(row))
            samples.append([n, thinking.day(row["ts"]), f"组{group} · {label}", text])
    if options.access.history and not any(ref["role"] == "user" for ref in refmap.values()):
        raise engine.ModelError("这段讨论暂时缺少可核对的本人原话。")
    if options.access.history and options.outcomes:
        thinking.add_outcomes(db, samples, refmap, date.today().isoformat(), 3)

    opening = [
        thinking.clean_quote(target.get(field), 400)
        for field in ("prompt", "title", "lead", "reason", "action")
    ]
    other = get(db, "feedback:" + request.id, {}) if options.access.feedback else {}
    prior = {
        "知己当初的提问或看法，可能有误": [x for x in opening if x],
        "本人已确认的相关记忆": related(db, target["refs"]) if options.access.ownMemory else [],
        "本人对原判断的评价": {"agree": "有帮助", "disagree": "不同意"}.get(other.get("vote"), ""),
        "本人补充": thinking.clean_quote(other.get("note"), 240),
    }
    if (
        options.access.feedback
        and not request.useAnswer
        and not answer.get("skip")
        and answer.get("text")
    ):
        prior["本人现在保存的回答"] = thinking.clean_quote(answer["text"], 500)
    prefix = (
        voice.EVIDENCE
        + "\n"
        + voice.REPLY
        + "\n只按本轮的引用材料编号填写 sources，之前的编号不再适用。"
        + options.instructions()
        + (
            ""
            if options.access.history
            else "\n历史取材已关闭，直接回应眼前这段对话，sources 必须为空数组。"
        )
        + "\n引用材料（编号、日期、说话人、片段）\n"
        + dump(samples)
        + "\n这次聊天的来由\n"
    )
    suffix = "\n本人刚说\n" + dump(thinking.clean_quote(request.text.strip(), 4000))

    def render(previous):
        history = recent(previous) if options.access.feedback else []
        return prefix + dump({**prior, "讨论经过": history}) + suffix

    if discussion is not None:
        saved = local(db, "discussion:" + request.id)
        if saved and saved["scope"] == thread_scope(options):
            # Include new turns from the other computer, never revive a deleted turn.
            known = set(saved["turns"])
            if known and known.issubset(t["id"] for t in turns):
                discussion.thread_id = saved["id"]
                discussion.title = saved["title"]
                discussion.continuation = render([t for t in turns if t["id"] not in known])
    return render(turns), refmap, target


def thread_scope(options):
    # A resumed thread retains its old context, even if we omit it from the next prompt.
    return {**options.access.model_dump(exclude={"actions"}), "outcomes": options.outcomes}


def reply(root, device, request, generate=None):
    with connect(root) as db:
        db.execute("BEGIN")
        options = analysis_options(db)
        data = read(db, request)
        discussion = engine.Discussion() if options.access.keepThreads else None
        prompt, refmap, target = context(db, request, options, data=data, discussion=discussion)
        turn_ids = [turn["id"] for turn in data[2]]
    produce = generate or engine.analyze
    result = produce(
        root, prompt, SCHEMA, profile=options.daily, period="talk", access=options.access,
        discussion=discussion,
    )
    text = thinking.clean_quote(result.get("reply"), 1300)
    numbers = result.get("sources")
    cites = thinking.select_refs(numbers, refmap)
    if not text or (numbers != [] and not cites):
        raise engine.ModelError("这条回复没有通过原话核对，没写入记录。")
    with connect(root) as db:
        db.execute("BEGIN IMMEDIATE")
        engine.ensure_active(db)
        current = analysis_options(db)
        latest = read(db, request)
        if (
            thread_scope(current) != thread_scope(options)
            or [t["id"] for t in latest[2]] != turn_ids
            or context(db, request, current, data=latest) != (prompt, refmap, target)
        ):
            raise engine.ModelError("你们聊的内容或资料刚刚变了，请重新发送。")
        # Keep turns independent so manual merges cannot overwrite either device's reply.
        parent = get(db, "feedback:" + request.last, {}) if request.last else {}
        key = "talk:" + uuid.uuid4().hex
        put(
            db,
            "feedback:" + key,
            dict(
                id=key,
                target=request.id,
                text=scrub(request.text.strip()),
                reply=text,
                ts=stamp(),
                depth=parent.get("depth", 0) + 1,
                refs=target["refs"],
                citations=cites,
                useAnswer=request.useAnswer,
            ),
            device,
        )
        # Commit the local association together with the validated reply. Thread IDs
        # never enter the replicated chat records or come from a browser request.
        binding = "discussion:" + request.id
        # The persistent thread hasn't seen this turn. Leave its cursor where
        # it was so the next continuation includes the local exchange.
        if discussion and discussion.local_only:
            return
        if discussion and discussion.thread_id:
            set_local(db, binding, {
                "id": discussion.thread_id, "title": discussion.title,
                "turns": [*turn_ids, key], "scope": thread_scope(options),
            })
        else:
            db.execute("DELETE FROM settings WHERE k=?", (binding,))


class TemporaryPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=800)
    reply: str = Field(max_length=600)


class TemporaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=4000)
    topic: str = Field(default="", max_length=300)
    history: list[TemporaryPair] = Field(default_factory=list, max_length=10)


def temporary(root, request, *, stop=None):
    """Only the caller holds the conversation. Never enter the normal reply queue."""
    text = thinking.clean_quote(request.text.strip(), 4000)
    if not text:
        raise engine.ModelError("请去掉口令、密钥等敏感信息再发送。")
    with connect(root) as db:
        profile = analysis_options(db).daily
    recent = []
    for pair in request.history:
        user = thinking.clean_quote(pair.text, 800)
        reply = thinking.clean_quote(pair.reply, 600)
        if user and reply:
            recent.append([user, reply])
    prompt = (
        voice.EVIDENCE + "\n这是一次临时聊天。只参考本窗口的内容，不假设认识对方。"
        "像朋友一样直接回应最后一句话，不要引用过往记录，也不要提议保存记忆。\n"
        + dump({"话题": thinking.clean_quote(request.topic), "本次对话": recent, "刚说": text})
    )
    result = engine.temporary(root, prompt, thinking.shape(reply=thinking.STR), profile, stop=stop)
    answer = thinking.clean_quote(result.get("reply"), 1500) if isinstance(result, dict) else ""
    if not answer:
        raise engine.ModelError("这次没收到有效回复，请重试。")
    return {"reply": answer}


class Removal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turns: list[Annotated[str, Field(pattern=r"^talk:[0-9a-f]{32}$")]] = Field(
        min_length=1, max_length=3000
    )
    answers: bool = False


def remove(root, device, request):
    """Remove only the exact turns shown for confirmation. Keep versioned tombstones."""
    with connect(root) as db:
        db.execute("BEGIN IMMEDIATE")
        wanted = set(request.turns)
        rows = {
            t["id"]: t for turns in conversations(db, owned(db)).values()
            for t in turns if t["id"] in wanted
        }
        if set(rows) != wanted:
            raise engine.ModelError("记录已变化，请刷新后重新选择。")
        removed_answers = 0
        for turn_id, turn in rows.items():
            put(db, "feedback:" + turn_id, {}, device, deleted=True)
            if not request.answers or not turn.get("useAnswer"):
                continue
            key = "answer:" + turn["target"]
            answer = get(db, key, {})
            # Never discard a later answer to the same question.
            if (not answer.get("skip") and answer.get("ts", 0) <= turn["ts"]
                    and answer.get("text") == turn["text"]):
                put(db, key, {}, device, deleted=True)
                removed_answers += 1
        remaining = conversations(db, owned(db))
        for target in {t["target"] for t in rows.values()}:
            db.execute("DELETE FROM settings WHERE k=?", ("discussion:" + target,))
            if target not in remaining and get(db, "feedback:pin:" + target):
                put(db, "feedback:pin:" + target, {}, device, deleted=True)
    return {"turns": len(rows), "answers": removed_answers}
