"""Personal research records in the existing one-way TwinSync record format.

Workspace data travels with the shared replica. Paths, SSH configuration, job clocks
and notification receipts always stay on this computer.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .common import get, local, put, set_local, stamp
from .library import owned, visible

PREFIX = "feedback:desk:"
MUTED = "feedback:skipdesk:"
PROJECT_FIELDS = ("keywords", "progress", "failures", "decisions", "questions", "next")
TASK_FIELDS = ("due", "remind", "person", "priority")
PUBLICATION_FIELDS = ("paperKey", "aliases", "authors", "url", "published", "bucket", "source",
                      "why", "method", "overlap", "advice")
Job = Literal["organize", "papers", "weekly"]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Settings(Form):
    autoOrganize: bool = True
    autoPapers: bool = True
    paperTime: str = Field("09:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    paperDays: int = Field(1, ge=1, le=365, strict=True)
    paperCount: int = Field(4, ge=1, le=5, strict=True)
    topics: str = Field("", max_length=400)
    autoWeekly: bool = True
    reminders: bool = True


def preferences(db, cfg):
    defaults = Settings(topics=str(cfg.get("paper_topics", ""))[:400])
    return Settings.model_validate(local(db, "research_options", defaults.model_dump()))


class Edit(Form):
    id: str = Field("", max_length=90)
    kind: Literal["project", "task", "note", "idea", "paper", "weekly"]
    title: str = Field(min_length=1, max_length=400)
    body: str = Field("", max_length=16000)
    project: str = Field("", max_length=90)
    keywords: str = Field("", max_length=400)
    progress: str = Field("", max_length=3000)
    failures: str = Field("", max_length=3000)
    decisions: str = Field("", max_length=3000)
    questions: str = Field("", max_length=3000)
    next: str = Field("", max_length=3000)
    due: str = ""
    remind: str = ""
    priority: Literal["high", "normal", "low"] = "normal"
    person: str = Field("", max_length=80)
    # Optional plain reference for manually added papers without an online record.
    citation: str = Field("", max_length=512)
    version: str = Field("", max_length=64)

    @field_validator("due", "remind")
    @classmethod
    def valid_time(cls, value):
        if value:
            parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M")
            if parsed.isoformat(timespec="minutes") != value:
                raise ValueError("请选择准确的时间")
        return value

    def values(self):
        fields = ["title", "body"]
        if self.kind == "project":
            fields.extend(PROJECT_FIELDS)
        elif self.kind != "weekly":
            fields.append("project")
            if self.kind == "task":
                fields.extend(TASK_FIELDS)
            if self.kind == "paper":
                fields.append("citation")
        return self.model_dump(include=set(fields))


class Change(Form):
    id: str = Field(max_length=90)
    action: Literal["delete", "archive", "resume", "done", "dismiss", "merge", "pin", "later"]
    target: str = Field("", max_length=90)
    version: str = Field("", max_length=64)


def ids(db, prefix=PREFIX):
    return db.execute(
        "SELECT k,body FROM replica WHERE k>=? AND k<? AND deleted=0", (prefix, prefix[:-1] + ";")
    )


def entries(db):
    threads = owned(db)
    result = [row for _, text in ids(db) if visible(row := json.loads(text), threads)]
    return sorted(result, key=lambda r: r["ts"], reverse=True)


def item(db, key, version=""):
    row = get(db, "feedback:" + key) if key.startswith("desk:") else None
    if not row or not visible(row, owned(db)):
        raise ValueError("这条记录已撤下，请刷新后重试。")
    if version and version != row.get("version"):
        raise ValueError("记录已有新变化，请重新打开再修改。")
    return row


def write(db, device, data):
    row = dict(data, version=uuid4().hex, ts=stamp())
    row.setdefault("id", "desk:" + uuid4().hex)
    row.setdefault("created", row["ts"])
    row.setdefault("status", "active")
    row.setdefault("origin", "manual")
    row.setdefault("refs", [])
    row.setdefault("body", "")
    put(db, "feedback:" + row["id"], row, device)
    return row


def normal(value):
    return re.sub(r"[\W_]+", "", value.casefold())


def signature(kind, value):
    return hashlib.sha256((kind + "\n" + value).encode("utf8")).hexdigest()


def fingerprints(row):
    kind = row["kind"]
    title = normal(row["title"])
    keys = {signature(kind, title or row["title"].strip())}
    keys.update(row.get("matches", []))
    if kind == "paper":
        for name in [row.get("paperKey", ""), *row.get("aliases", [])]:
            if name:
                keys.add(signature(kind, name.lower()))
    elif kind == "weekly":
        keys.add(signature(kind, row["start"]))
    return keys


def muted(db):
    return {key[len(MUTED):] for key, _ in ids(db, MUTED)}


def duplicate(rows, data, *, fuzzy=False):
    title = normal(data["title"])
    marks = fingerprints(data)
    for row in rows:
        if row["kind"] != data["kind"] or row["id"] == data.get("id"):
            continue
        if data["kind"] == "task":
            if row.get("project") and data.get("project") and row["project"] != data["project"]:
                continue
            # A recurring meeting can have the same title on two different days.
            if row.get("due") and data.get("due") and row["due"][:10] != data["due"][:10]:
                continue
        if marks & fingerprints(row):
            return row
        if fuzzy and len(title) >= 8 and SequenceMatcher(None, title, normal(row["title"])).ratio() >= .9:
            return row
    return None


def save(db, device, data):
    old = item(db, data.id, data.version) if data.id else {}
    if data.kind == "weekly" and not old:
        raise ValueError("请从周报页生成。")
    fields = data.values()
    if old and old["kind"] != data.kind:
        raise ValueError("记录类型已改变。")
    if fields.get("project") and item(db, data.project)["kind"] != "project":
        raise ValueError("请选择科研项目。")
    if fields.get("remind") and fields["remind"] != old.get("remind"):
        if fields["remind"] < datetime.now().isoformat(timespec="minutes"):
            raise ValueError("提醒时间已过去，请换一个时间。")
    row = dict(old, **fields, kind=data.kind)
    if duplicate(entries(db), row):
        raise ValueError("已有同名或相同记录，请直接在原记录上编辑。")
    if old and old["title"] != data.title:
        row["matches"] = sorted(fingerprints(old))
    locked = {key for key, val in fields.items() if (key in old or val) and val != old.get(key)}
    row["locked"] = sorted(set(row.get("locked", [])) | locked)
    if data.kind == "task" and old.get("remind") != data.remind:
        row["reminderId"] = uuid4().hex
    restore(db, device, row)
    return write(db, device, row)


def restore(db, device, row):
    # Only an explicit new entry can re-enable an ignored topic.
    for token in (fingerprints(row) | ref_marks(row)) & muted(db):
        put(db, MUTED + token, {}, device, deleted=True)


def remove(db, device, row):
    for token in fingerprints(row) | ref_marks(row):
        put(db, MUTED + token, {"id": "skipdesk:" + token}, device)
    put(db, "feedback:" + row["id"], {}, device, deleted=True)


def combined_refs(left, right):
    unique = {r["mid"]: r for r in left + right}
    return sorted(unique.values(), key=lambda r: r["ts"], reverse=True)[:24]


def relocate(db, device, source, target):
    """Merge or unlink project references; never erase the linked work."""
    was = source["id"]
    link = target["id"] if target else ""
    if target:
        if target["kind"] != "project" or link == was:
            raise ValueError("请选择另一项科研项目。")
        for key in ("body", *PROJECT_FIELDS):
            value = source.get(key, "")
            if not value or value in target.get(key, ""):
                continue
            combined = (target.get(key, "") + "\n" + value).strip()
            if len(combined) > Edit.model_fields[key].metadata[0].max_length:
                raise ValueError("合并后内容太长，请先精简项目记录。")
            target[key] = combined
        target["refs"] = combined_refs(target["refs"], source["refs"])
        target["matches"] = sorted(set(target.get("matches", [])) | fingerprints(source))
        target["locked"] = sorted(set(target.get("locked", [])) | set(source.get("locked", [])))
        target["files"] = list(dict.fromkeys(target.get("files", []) + source.get("files", [])))
        write(db, device, target)
    for row in entries(db):
        if row.get("project") == was:
            write(db, device, dict(row, project=link))
    paths = local(db, "research_sources", {})
    if was in paths:
        previous = paths.pop(was)
        if link:
            paths[link] = list({json.dumps(x, sort_keys=True): x for x in paths.get(link, []) + previous}.values())
        set_local(db, "research_sources", paths)


def change(db, device, data):
    row = item(db, data.id, data.version)
    if data.action in ("delete", "merge"):
        if data.action == "merge" and row["kind"] != "project":
            raise ValueError("仅科研项目可以合并。")
        if row["kind"] == "project":
            target = item(db, data.target) if data.action == "merge" else None
            relocate(db, device, row, target)
        if data.action == "merge":
            put(db, "feedback:" + data.id, {}, device, deleted=True)
        else:
            remove(db, device, row)
        return
    if data.action == "pin":
        row["pinned"] = not row.get("pinned")
    elif data.action == "archive":
        row["status"] = "archived"
    elif data.action == "resume":
        row["status"] = "active"
        row.pop("completed", None)
    elif row["kind"] != "task":
        raise ValueError("此操作只能用于待办。")
    elif data.action == "done":
        row.update(status="done", completed=stamp(), suggestDone=False)
    elif data.action == "dismiss":
        row["suggestDone"] = False
        row["dismissed"] = stamp()
    elif data.action == "later":
        today = datetime.now().replace(second=0, microsecond=0)
        due = datetime.fromisoformat(row["due"]) if row.get("due") else today.replace(hour=9, minute=0)
        delta = max(1, (today.date() - due.date()).days + 1)
        row["due"] = (due + timedelta(days=delta)).isoformat(timespec="minutes")
        if row.get("remind"):
            alert = datetime.fromisoformat(row["remind"]) + timedelta(days=delta)
            row.update(remind=max(alert, today + timedelta(minutes=5)).isoformat(timespec="minutes"),
                       reminderId=uuid4().hex)
        row["locked"] = sorted(set(row.get("locked", [])) | {"due", "remind"})
    return write(db, device, row)

def ref_marks(row):
    return {signature(row["kind"], "ref:" + ref["mid"]) for ref in row.get("refs", [])}


def apply_findings(db, device, findings, *, checked_at):
    """Resolve project labels before their linked rows, always against current records."""
    rows = {r["id"]: r for r in entries(db)}
    ignored = muted(db)
    by_name = {normal(r["title"]): r["id"] for r in rows.values() if r["kind"] == "project"}
    changed = set()
    for data in sorted(findings, key=lambda r: r["kind"] != "project"):
        kind = data["kind"]
        if kind not in ("project", "task", "idea") or not data.get("title"):
            continue
        if kind != "project" and data.get("project"):
            link = data["project"]
            pid = link if link in rows else by_name.get(normal(link))
            if not pid or rows[pid]["kind"] != "project" or rows[pid]["status"] != "active":
                continue
            data = dict(data, project=pid)
        old = rows.get(data.get("id"))
        if old and old["kind"] != kind:
            continue
        if not old:
            old = duplicate(rows.values(), data, fuzzy=True)
        if old and old.get("status") != "active":
            continue
        if not old and (ignored & (fingerprints(data) | ref_marks(data)) or data.get("id")):
            continue
        clean = {k: data[k] for k in Edit.model_fields if k in data and k not in ("version", "id")}
        try:
            fields = Edit(**clean).values()
        except ValueError:
            continue
        refs = data.get("refs", [])
        files = data.get("files", [])
        if not refs and not (kind == "project" and old and files):
            continue
        if not old:
            if kind == "task" and data.get("suggestDone"):
                continue
            row = dict(fields, origin="auto", kind=kind, refs=combined_refs([], refs), files=files)
        else:
            row = dict(old)
            if kind == "project":
                by_name[normal(data["title"])] = row["id"]
                if normal(data["title"]) != normal(row["title"]):
                    row["matches"] = sorted(set(old.get("matches", [])) | fingerprints(data))
                for k, v in fields.items():
                    if k != "title" and v and k not in old.get("locked", []):
                        row[k] = v
                if files:
                    row["files"] = files
            elif kind == "task" and data.get("suggestDone"):
                if any(r["ts"] > old.get("dismissed", 0) for r in refs):
                    row["suggestDone"] = True
            elif old.get("origin") == "auto":
                for k in ("project", "due", "remind", "person"):
                    if fields.get(k) and not old.get(k) and k not in old.get("locked", []):
                        row[k] = fields[k]
            if row == old and kind != "project":
                continue
            # Keep manually entered text even when its supporting thread is later reassigned.
            row["refs"] = combined_refs(old.get("refs", []), refs)
            if row == old:
                continue
        if row.get("remind") and not old and row["remind"] < checked_at:
            row["remind"] = ""
        saved = write(db, device, row)
        rows[saved["id"]] = saved
        if kind == "project":
            by_name[normal(saved["title"])] = saved["id"]
        changed.add(saved["id"])
    return len(changed)


def withdraw(db, key, row, device):
    """Remove an AI-derived record when a source disappears, preserving user text."""
    if row.get("origin") != "manual" and "title" not in row.get("locked", []):
        if row["kind"] == "project":
            relocate(db, device, row, None)
        put(db, key, {}, device, deleted=True)
        return
    keep = {"id", "kind", "status", "created", "title", "pinned", "locked", "origin",
            "matches", "completed", "reminderId"} | set(row.get("locked", []))
    write(db, device, {k: v for k, v in row.items() if k in keep})


def import_paper(db, device, article, project="", *, manual=False):
    rows = entries(db)
    if project and item(db, project)["kind"] != "project":
        raise ValueError("请选择科研项目。")
    row = {key: article[key] for key in PUBLICATION_FIELDS if article.get(key)}
    row.update(kind="paper", title=article["title"], body=article.get("body", ""),
               origin="manual" if manual else "auto", project=project)
    if duplicate(rows, row):
        if manual:
            raise ValueError("论文已在列表中，无需重复添加。")
        return
    if manual:
        restore(db, device, row)
    elif fingerprints(row) & muted(db):
        return
    return write(db, device, row)
