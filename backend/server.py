"""Local API and a separate, single-device Tailscale entry point."""

from __future__ import annotations

import asyncio
import base64
import io
import os
import re
import subprocess
from datetime import date as CalendarDate
from typing import Literal
from urllib.parse import quote

import qrcode
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import __version__, continuity, dialogue, engine, ownership, snapshot, thinking
from .common import DEFAULTS, PORT, REMOTE, connect, get, local, put, set_local, stamp, web_dir
from .library import (
    activity,
    discover,
    find_in_thread,
    inventory,
    message_page,
    conversations,
    replaced_memories,
    owned,
    trail,
    visible,
)
from .options import (
    AnalysisOptions,
    DesktopOptions,
    Profile,
    analysis_options,
    save_desktop,
)


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Excerpts(Content):
    ids: list[str] = Field(min_length=1, max_length=24)


class AccessSetting(Content):
    enabled: bool


class AppClient(Content):
    node: str = Field(max_length=128)


class Settings(Content):
    analysisOptions: AnalysisOptions | None = None
    desktop: DesktopOptions | None = None
    time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    enabled: bool
    notify: bool
    name: str = Field(min_length=1, max_length=16)


class Identity(Content):
    ids: list[str] = Field(min_length=1, max_length=500)
    owner: Literal["mine", "other", "unknown"]


class Feedback(Content):
    id: str = Field(max_length=180)
    star: bool = False
    vote: Literal["agree", "disagree", "later", ""] = ""
    note: str = Field(default="", max_length=1200)


    status: Literal["", "done", "mute", "later"] | None = None
    replaces: str | None = Field(default=None, max_length=180)


class Flag(Content):
    id: str = Field(max_length=180)
    enabled: bool


class Answer(Content):
    question: str = Field(max_length=180)
    text: str = Field(default="", max_length=4000)
    skip: bool = False


class CodexLink(Content):
    threadId: str = Field(default="", max_length=70)
    text: str = Field(default="", max_length=4000)


class Analysis(Content):
    profile: Profile | None = None
    period: str = Field(default="", pattern=r"^(?:20\d{2}(?:-(?:0[1-9]|1[0-2]))?)?$")


def create_app(worker, *, mobile=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    root = worker.root
    phone = worker.phone
    host = phone.host
    allowed = {f"{host}:{REMOTE}"} if mobile else {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
    dist = web_dir(root)
    if not mobile and not worker.paused:
        worker.search.warmup()

    @app.middleware("http")
    async def protect(request, call_next):
        raw_host = request.headers.get("host", "")
        remote = request.client.host if request.client else ""
        url_path = request.url.path
        local_client = remote in {"127.0.0.1", "::1"}
        if raw_host not in allowed or not (phone.known_address(remote) if mobile else local_client):
            return Response(status_code=403)
        origin = request.headers.get("origin")
        if origin and origin != "http://" + raw_host:
            return Response(status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site" and url_path.startswith("/api/"):
            return Response(status_code=403)
        if request.method != "GET" and (
            request.method != "POST" or request.headers.get("x-zhiji") != "1"
        ):
            return Response(status_code=403)
        if mobile and not await asyncio.to_thread(
            phone.permits, remote, fresh=url_path in {"/", "/index.html"}
        ):
            message = "此手机暂时无法访问。请在电脑的「我的 → 手机访问」检查开关和 Tailscale 连接。"
            headers = {"Cache-Control": "no-store"}
            if url_path.startswith("/api/"):
                return JSONResponse({"detail": message}, status_code=401, headers=headers)
            return Response(message, status_code=403, media_type="text/plain", headers=headers)
        if url_path.startswith("/api/"):
            if int(request.headers.get("content-length") or 0) > 150000:
                return Response(status_code=413)
            if request.headers.get("x-zhiji") != "1" and not url_path.startswith("/api/export/"):
                return Response(status_code=403)
            if worker.paused and (
                url_path == "/api/models"
                or (
                    request.method == "POST"
                    and url_path not in {"/api/pause", "/api/excerpts", "/api/mobile-access", "/api/mobile-client"}
                )
            ):
                return JSONResponse(
                    {"detail": "这台电脑已暂停，请先恢复运行。"},
                    status_code=409,
                    headers={"Cache-Control": "no-store"},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = (
            "no-store" if not url_path.startswith("/assets/") else "public, max-age=86400"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; "
            "object-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.get("/api/hello")
    def hello():
        return dict(name="zhiji", version=__version__, mobile=mobile, device=worker.device)

    @app.get("/api/mobile-link")
    def mobile_link():
        if mobile:
            raise HTTPException(403, "请在电脑端查看手机入口。")
        if not phone.url:
            raise HTTPException(409, "尚未配置 Tailscale 手机访问地址。")
        qr = qrcode.QRCode(box_size=7, border=4)
        qr.add_data(phone.url)
        output = io.BytesIO()
        qr.make_image(fill_color="#143f38", back_color="white").save(output, format="PNG")
        return {
            "url": phone.url,
            "qr": "data:image/png;base64," + base64.b64encode(output.getvalue()).decode(),
        }

    @app.post("/api/mobile-access")
    def mobile_access(data: AccessSetting):
        if mobile:
            raise HTTPException(403, "请在电脑端管理手机访问。")
        try:
            phone.set_enabled(data.enabled)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return {"enabled": phone.enabled}

    @app.get("/api/mobile-client")
    def mobile_clients():
        if mobile:
            raise HTTPException(403, "请在电脑端管理手机访问。")
        return phone.clients()

    @app.post("/api/mobile-client")
    def mobile_client(data: AppClient):
        if mobile:
            raise HTTPException(403, "请在电脑端管理手机访问。")
        try:
            phone.set_client(data.node)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return {"ok": True}

    @app.post("/api/pause")
    def pause(data: AccessSetting):
        worker.set_paused(data.enabled)
        return {"paused": worker.paused}

    @app.get("/api/state")
    def read(since: str = ""):
        data = snapshot.state(worker, since=since)
        if data is None:
            return {"unchanged": True}
        data["mobile"] = mobile
        data["researchAvailable"] = True
        data["version"] = __version__
        data["mobileReady"] = getattr(worker, "mobile_ready", False)
        data["peerUrl"] = worker.cfg.get("peer_url", "")
        return data

    @app.get("/api/models")
    def models():
        try:
            return engine.catalog(root)
        except (engine.ModelError, OSError) as e:
            detail = str(e) if isinstance(e, engine.ModelError) else "本机 Codex 暂不可用。"
            raise HTTPException(503, detail) from None

    @app.get("/api/codex-sessions")
    def sessions():
        if mobile:
            raise HTTPException(403, "请在电脑端打开 Codex。")
        with connect(root) as db:
            return local(db, "codex_sessions", [])

    @app.post("/api/codex-open")
    def open_codex(data: CodexLink):
        # The desktop app owns approvals and execution. This endpoint can only
        # navigate to a known local thread or fill a draft, never run a command.
        if mobile:
            raise HTTPException(403, "请在电脑端操作。")
        with connect(root) as db:
            if data.threadId:
                if (
                    data.text
                    or not re.fullmatch(r"[a-fA-F0-9-]{36}", data.threadId)
                    or not any(row["id"] == data.threadId for row in local(db, "codex_sessions", []))
                ):
                    raise HTTPException(404, "未找到这个知己会话。")
                url = "codex://threads/" + data.threadId
            else:
                if not analysis_options(db).access.actions:
                    raise HTTPException(403, "请在记忆与权限里开启交给 Codex 执行。")
                message = data.text.strip()
                if not message or "\x00" in message:
                    raise HTTPException(400, "请写下要交给 Codex 的任务。")
                url = "codex://threads/new?prompt=" + quote(message, safe="")
                if len(url) > 7500:
                    raise HTTPException(400, "任务太长，请缩短后再试。")
        try:
            os.startfile(url)
        except (AttributeError, OSError):
            raise HTTPException(409, "未能打开 Codex，请检查桌面应用是否可用。") from None
        return {"ok": True}

    @app.post("/api/prefs")
    def settings(data: Settings):
        if mobile and data.desktop is not None:
            raise HTTPException(403, "请在电脑端修改启动和后台选项。")
        options = data.model_dump(exclude={"desktop", "analysisOptions"})
        options["name"] = options["name"].strip() or worker.cfg.get("default_name") or DEFAULTS["name"]
        with connect(root) as db:
            if data.analysisOptions is not None:
                old = analysis_options(db).access
                new = data.analysisOptions.access
                if mobile and old.actions != new.actions:
                    raise HTTPException(403, "请在电脑端调整执行权限。")
                if old != new and ("analysis" in worker.running or "talk" in worker.running):
                    raise HTTPException(409, "请等当前分析或对话结束后再切换记忆与权限。")
            if data.desktop is not None:
                try:
                    save_desktop(root, db, data.desktop)
                except (OSError, subprocess.SubprocessError):
                    raise HTTPException(409, "未能修改本机启动项，设置未保存。") from None
            if data.analysisOptions is not None:
                set_local(db, "analysis_options", data.analysisOptions.model_dump())
            put(db, "preference:main", options, worker.device)
        return {"ok": True}

    @app.post("/api/feedback")
    def feedback(data: Feedback):
        if not data.id.startswith(("insight:", "memory:")):
            raise HTTPException(400, "无效记录")
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            row = get(db, data.id)
            threads = owned(db)
            if not row or not visible(row, threads):
                raise HTTPException(404, "找不到此记录")
            old = get(db, "feedback:" + data.id, {})
            item = {**old, **data.model_dump(exclude_none=True), "ts": stamp()}
            if data.id.startswith("insight:"):
                if data.replaces is not None:
                    raise HTTPException(400, "只能替换记忆")
                if data.status is not None and (data.status != old.get("status")
                        or (data.status == "later" and old.get("until", 0) <= stamp())):
                    item["statusAt"] = stamp()
                    item["until"] = stamp() + 7 * 86400 if data.status == "later" else 0
            else:
                if data.status is not None:
                    raise HTTPException(400, "进度仅用于洞察")
                if data.vote != "agree":
                    item["replaces"] = ""
                parent = item.get("replaces")
                if parent:
                    other = get(db, parent)
                    superseded = replaced_memories(db, threads)
                    if (not parent.startswith("memory:") or not other or not visible(other, threads)
                            or parent == data.id or other["ts"] > row["ts"]
                            or data.id in superseded or superseded.get(parent, data.id) != data.id
                            or get(db, "feedback:" + parent, {}).get("vote") != "agree"):
                        raise HTTPException(409, "请选一条更早、仍然生效的已确认记忆。")
                if (old.get("vote", ""), old.get("note", ""), old.get("replaces", "")) != (
                    data.vote, data.note, item.get("replaces", "")
                ):
                    changes = list(old.get("changes", []))
                    if not changes and (old.get("note") or old.get("vote")):
                        changes.append(dict(ts=old.get("ts", row["ts"]), vote=old.get("vote", ""), text=old.get("note", "")))
                    changes.append(dict(ts=item["ts"], vote=data.vote, text=data.note))
                    item["changes"] = changes
            put(db, "feedback:" + data.id, item, worker.device)
        if data.id.startswith("memory:"):
            snapshot.publish_files(root)
        return {"ok": True}

    @app.get("/api/journeys")
    def journeys():
        with connect(root) as db:
            db.execute("BEGIN")
            return continuity.journeys(db, analysis_options(db).access.history)

    @app.post("/api/letter/read")
    def mark_letter(data: Flag):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            item = get(db, data.id)
            if not data.id.startswith(continuity.LETTER) or not item or not visible(item, owned(db)):
                raise HTTPException(404, "这封信已撤下")
            put(db, "feedback:read:" + data.id, {"refs": item["refs"]}, worker.device, not data.enabled)
        return {"ok": True}

    @app.post("/api/talk/pin")
    def pin(data: Flag):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            topic = get(db, data.id)
            if not topic or data.id not in conversations(db, owned(db)):
                raise HTTPException(404, "没有找到这段聊天")
            put(db, "feedback:pin:" + data.id, {"refs": topic["refs"]}, worker.device, not data.enabled)
        return {"ok": True}

    @app.get("/api/rules")
    def rules():
        if mobile:
            raise HTTPException(403, "请在电脑上查看归属规则。")
        return ownership.current(root)

    @app.post("/api/rules")
    def update_rules(data: ownership.Rules):
        if mobile:
            raise HTTPException(403, "请在电脑上修改归属规则。")
        try:
            return ownership.save(worker, data)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    @app.get("/api/suggestions")
    def suggestions():
        return ownership.suggestions(worker)

    @app.post("/api/talk/temporary")
    def temporary_chat(data: dialogue.TemporaryRequest, request: Request):
        if not worker.temporary_lock.acquire(blocking=False):
            raise HTTPException(409, "上一条临时消息还在处理，请稍后重试。")
        try:
            result = worker.temporary_reply(data)
            if mobile and not phone.permits(request.client.host if request.client else "", fresh=True):
                raise HTTPException(401, "此手机暂未获准访问")
            return result
        except engine.ModelError as exc:
            raise HTTPException(409, str(exc)) from None
        except OSError:
            raise HTTPException(503, "本机 Codex 暂不可用。") from None
        finally:
            worker.temporary_lock.release()

    @app.post("/api/talk/delete")
    def remove_turns(data: dialogue.Removal):
        if any(job in worker.running for job in ("talk", "analysis")):
            raise HTTPException(409, "知己正在处理记录，结束后再删除。")
        try:
            return dialogue.remove(root, worker.device, data)
        except engine.ModelError as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/api/talk")
    def talk(data: dialogue.Request):
        with connect(root) as db:
            db.execute("BEGIN")
            try:
                dialogue.read(db, data)
            except engine.ModelError as exc:
                raise HTTPException(409, str(exc)) from None
        if not worker.queue("talk", worker.reply, data):
            raise HTTPException(409, "知己正在回复上一条，请稍等。")
        return {"ok": True}

    @app.post("/api/answer")
    def answer(data: Answer):
        text = data.text.strip()
        if not data.question.startswith("question:") or (not text and not data.skip):
            raise HTTPException(400, "请先写下回答")
        with connect(root) as db:
            q = get(db, data.question)
            if not q or not visible(q, owned(db)):
                raise HTTPException(404, "找不到此问题")
            put(
                db,
                "answer:" + data.question,
                dict(question=data.question, text=text, skip=data.skip, ts=stamp()),
                worker.device,
            )
        return {"ok": True}

    @app.get("/api/library")
    def threads():
        with connect(root) as db:
            return inventory(db)

    @app.post("/api/identity")
    def owner(data: Identity):
        try:
            worker.history.assign(data.ids, data.owner)
        except ValueError as e:
            raise HTTPException(404, "找不到对应的本机对话") from e
        snapshot.publish_files(root)
        worker.queue("index", worker.index)
        return {"ok": True}

    @app.post("/api/excerpts")
    def excerpts(data: Excerpts):
        result = {}
        with connect(root) as db:
            db.execute("BEGIN")
            threads = owned(db)
            for key in dict.fromkeys(data.ids):
                if not key.startswith("message:"):
                    continue
                msg = get(db, key)
                if (
                    not msg
                    or msg.get("id") != key
                    or msg.get("tid") not in threads
                    or not key.startswith("message:" + msg["tid"] + ":")
                    or msg.get("role") not in ("user", "assistant")
                ):
                    continue
                body = " ".join(msg["text"].split())
                result[key] = dict(
                    role=msg["role"], text=body[:150] + ("…" if len(body) > 150 else ""),
                    **({"quotes": msg["quotes"]} if msg.get("quotes") else {}),
                )
        return result

    @app.get("/api/messages/find")
    def find(tid: str, q: str):
        with connect(root) as db:
            db.execute("BEGIN")
            return find_in_thread(db, tid, q.strip()[:150])

    @app.get("/api/messages")
    def context(tid: str, mid: str = "", before: int = 0, after: int = 0):
        with connect(root) as db:
            db.execute("BEGIN")
            page = message_page(db, tid, mid, max(0, before), max(0, after))
            if not page:
                raise HTTPException(404, "这条对话未收录或已移出")
            return page

    @app.get("/api/activity")
    def calendar(date: str | None = None):
        if date is not None:
            try:
                if CalendarDate.fromisoformat(date).isoformat() != date:
                    raise ValueError
            except ValueError:
                raise HTTPException(400, "请选择有效的日期") from None
        with connect(root) as db:
            db.execute("BEGIN")
            return activity(db, date)

    @app.get("/api/trail")
    def timeline(q: str, month: str = "", newest: bool = False, offset: int = 0):
        with connect(root) as db:
            db.execute("BEGIN")
            return trail(db, q.strip()[:150], month, newest, max(0, offset))

    @app.get("/api/search")
    def search(
        q: str,
        role: Literal["user", "assistant"] | None = None,
        mode: Literal["smart", "exact"] = "smart",
    ):
        term = q.strip()[:150]
        if not term:
            return []
        with connect(root) as db:
            db.execute("BEGIN")
            return discover(db, worker.search, term, role, mode == "smart" and not worker.paused)

    @app.post("/api/analyze")
    def analyze(data: Analysis):
        with connect(root) as db:
            if not analysis_options(db).access.history:
                raise HTTPException(
                    409, "请在「记忆与权限」开启检索本人历史聊天，才能生成有原文依据的分析。"
                )
        if data.period:
            try:
                start, end = thinking.period_dates(data.period)
            except ValueError:
                raise HTTPException(400, "请选择有效的月份或年份")
            if start > end:
                raise HTTPException(400, "这个日期还没有到来")
        if not worker.queue("analysis", worker.analyze, data.period, True, data.profile):
            raise HTTPException(409, "已经在分析了")
        return {"ok": True}

    @app.post("/api/refresh")
    def refresh():
        if not worker.queue("refresh", worker.refresh):
            raise HTTPException(409, "正在更新对话")
        return {"ok": True}

    @app.get("/api/export/{period}")
    def export(period: str):
        with connect(root) as db:
            report = get(db, "report:" + period)
            if not report or not visible(report, owned(db)):
                raise HTTPException(404, "没有找到这份回顾")
            return HTMLResponse(
                snapshot.report_html(report),
                headers={"Content-Disposition": f'attachment; filename="Zhiji-{period}.html"'},
            )

    @app.get("/api/export/weekly/{key}")
    def export_weekly(key: str):
        with connect(root) as db:
            row = get(db, "feedback:desk:" + key) if re.fullmatch(r"[0-9a-f]{32}", key) else None
            if not row or row.get("kind") != "weekly" or not visible(row, owned(db)):
                raise HTTPException(404, "没有找到这份科研周报")
        start, end = row["start"], row["end"]
        dates = "" if start in row["title"] else f"{start} — {end}\n\n"
        body = row["body"]
        headings = r"(?m)^(本周进展|问题与待核对|下周计划)$"
        if re.search(headings, body):
            body = re.sub(r"(?m)^• ", "- ", re.sub(headings, r"## \1", body))
        filename = quote(f"科研周报-{start}.md")
        return Response(
            f"# {row['title']}\n\n{dates}{body}\n", media_type="text/markdown",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )

    from .research_api import routes
    app.include_router(routes(worker, mobile=mobile))
    if dist.exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="app")
    return app
