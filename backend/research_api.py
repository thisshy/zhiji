"""Research records on trusted devices. Only the desktop can bind folders or launch a browser."""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import Field

from . import engine, papers, project_sources, research, research_ai, workspace as ws
from .common import connect, local, set_local
from .options import analysis_options


class Capture(ws.Form):
    text: str = Field(min_length=1, max_length=4000)
    assist: bool = False


class JobRequest(ws.Form):
    name: ws.Job
    previous: bool = True


class Citation(ws.Form):
    value: str = Field(min_length=1, max_length=512)
    project: str = Field("", max_length=90)


class Bind(ws.Form):
    id: str = Field(max_length=90)
    remove: bool = False
    source: project_sources.Source


class OpenPaper(ws.Form):
    id: str = Field(max_length=90)


@contextmanager
def guarded():
    try:
        yield
    except (ValueError, engine.ModelError) as exc:
        detail = str(exc) if type(exc) in (ValueError, engine.ModelError) else "请检查填写的内容。"
        raise HTTPException(409, detail) from None


def routes(worker, *, mobile=False):
    api = APIRouter(prefix="/api/research")

    def present(row):
        if not mobile:
            return row
        return {k: v for k, v in row.items() if k not in {"files", "matches", "reminderId", "locked"}}

    @contextmanager
    def editing():
        with guarded(), connect(worker.root) as db:
            db.execute("BEGIN IMMEDIATE")
            engine.ensure_active(db)
            yield db

    @api.get("")
    def desk():
        with connect(worker.root) as db:
            db.execute("BEGIN")
            rows = ws.entries(db)
            sources = {} if mobile else local(db, "research_sources", {})
            return dict(
                entries=[present(row) for row in rows],
                options=ws.preferences(db, worker.cfg).model_dump(),
                jobs=local(db, "research_runs", {}),
                sources={r["id"]: sources[r["id"]] for r in rows if r["id"] in sources},
                hosts={} if mobile else worker.cfg.get("research_hosts", {}),
            )

    @api.post("/settings")
    def settings(data: ws.Settings):
        with editing() as db:
            set_local(db, "research_options", data.model_dump())
        return {"ok": True}

    @api.post("/save")
    def save(data: ws.Edit):
        with editing() as db:
            return present(ws.save(db, worker.device, data))

    @api.post("/change")
    def change(data: ws.Change):
        with editing() as db:
            return present(ws.change(db, worker.device, data) or {"ok": True})

    @api.post("/capture")
    def capture(data: Capture):
        stop = worker._pause
        with guarded():
            with connect(worker.root) as db:
                options = analysis_options(db)
                rows = [r for r in ws.entries(db) if r["kind"] == "project"]
            generate = research.model(worker, "capture", options, stop) if data.assist else None
            proposal = research_ai.classify(data.text, entries=rows, now=datetime.now(), generate=generate)
            if stop.is_set():
                raise ValueError("本机已暂停。")
            return proposal

    def bind(data: Bind):
        source = data.source
        if not data.remove:
            with guarded():
                source = project_sources.validate_source(
                    source, allowed_roots=research.source_roots(worker, source.host)
                )
        with editing() as db:
            if ws.item(db, data.id)["kind"] != "project":
                raise ValueError("请先选择项目。")
            mapping = local(db, "research_sources", {})
            selected = mapping.get(data.id, [])
            value = source.model_dump()
            if data.remove:
                selected = [s for s in selected if s != value]
            elif value not in selected:
                if len(selected) >= 4:
                    raise ValueError("一个项目最多关联四个取材目录。")
                selected.append(value)
            if selected:
                mapping[data.id] = selected
            else:
                mapping.pop(data.id, None)
            set_local(db, "research_sources", mapping)
        return {"ok": True}

    @api.post("/paper")
    def import_paper(data: Citation):
        stop = worker._pause
        with guarded():
            article = papers.fetch_one(data.value)
        with editing() as db:
            if stop.is_set():
                raise ValueError("已取消导入。")
            return present(ws.import_paper(db, worker.device, article, data.project, manual=True))

    def open_original(data: OpenPaper):
        with guarded(), connect(worker.root) as db:
            row = ws.item(db, data.id)
            url = row.get("url", "")
            if (row["kind"] != "paper" or urlsplit(url).scheme != "https"
                    or urlsplit(url).netloc not in {"arxiv.org", "inspirehep.net", "doi.org"}
                    or not papers.canonical_paper(url)):
                raise ValueError("没有可用的论文原文链接。")
        try:
            os.startfile(url)
        except (AttributeError, OSError):
            raise HTTPException(409, "未能打开浏览器，请复制链接。") from None
        return {"ok": True}

    if not mobile:
        api.post("/source")(bind)
        api.post("/visit")(open_original)

    @api.post("/run")
    def run(data: JobRequest):
        if not worker.queue("research", research.run, worker, data.name, data.previous, True):
            raise HTTPException(409, "科研整理还在进行，请稍候。")
        return {"ok": True}
    return api
