"""Desktop research desk. The existing worker owns timers, cancellation and notifications."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import partial
import logging

from . import engine, papers, project_sources, research_ai, workspace as ws
from .common import connect, local, prefs, set_local, stamp
from .library import source
from .options import analysis_options

log = logging.getLogger("zhiji")
LABELS = {"organize": "项目整理", "papers": "论文推荐", "weekly": "科研周报", "capture": "随手记"}


def week_window(today, previous):
    start = today - timedelta(days=today.weekday() + (7 if previous else 0))
    return start.isoformat(), (start + timedelta(days=6) if previous else today).isoformat()


def source_roots(worker, host):
    return worker.cfg.get("research_hosts", {}).get(host, [])


def send_reminders(worker, now):
    """Notify once per scheduled occurrence, including a reminder missed while asleep."""
    due = now.isoformat(timespec="minutes")
    with connect(worker.root) as db:
        db.execute("BEGIN IMMEDIATE")
        if local(db, "paused", False):
            return
        receipts = local(db, "research_reminded", {})
        next_receipts = {}
        messages = []
        for row in ws.entries(db):
            alert = row.get("remind")
            if row["kind"] != "task" or row["status"] != "active" or not alert or alert > due:
                continue
            key = row["id"]
            occurrence = alert + row.get("reminderId", "")
            if receipts.get(key) != occurrence:
                messages.append(row["title"])
            next_receipts[key] = occurrence
        if next_receipts != receipts:
            set_local(db, "research_reminded", next_receipts)
    if messages and not worker.paused:
        tail = f" 等 {len(messages)} 项" if len(messages) > 1 else ""
        worker.notify("待办提醒 · " + messages[0][:66] + tail)


def due_jobs(now, settings, general, options, runs):
    """Return one job at a time. Failure cooldowns are independent per feature."""
    day = now.date()
    hhmm = now.strftime("%H:%M")

    def ready(name, interval):
        record = runs.get(name, {})
        if record.get("status") == "error" and now.timestamp() - record.get("at", 0) < 6 * 3600:
            return False
        last = record.get("date")
        return not last or day >= date.fromisoformat(last) + timedelta(days=interval)

    if (settings.autoOrganize and general["enabled"] and options.access.history
            and hhmm >= general["time"] and ready("organize", options.intervalDays)):
        return "organize"
    if settings.autoPapers and hhmm >= settings.paperTime and ready("papers", settings.paperDays):
        return "papers"
    if settings.autoWeekly and (day.weekday() or hhmm >= "09:00") and ready("weekly", 0):
        if runs.get("weekly", {}).get("closed") != week_window(day, True)[0]:
            return "weekly"
    return ""


def tick(worker, now=None):
    if worker.paused:
        return
    now = now or datetime.now()
    with connect(worker.root) as db:
        settings = ws.preferences(db, worker.cfg)
        general = prefs(db)
        options = analysis_options(db)
        runs = local(db, "research_runs", {})
    if settings.reminders:
        send_reminders(worker, now)
    if any(name in worker.running for name in ("analysis", "research", "talk", "refresh")):
        return
    name = due_jobs(now, settings, general, options, runs)
    if name:
        worker.queue("research", run, worker, name, True, False)


def model(worker, name, options, stop):
    return partial(engine.analyze, worker.root, access=options.access, stop=stop,
                   profile=options.for_run("weekly" if name == "weekly" else ""),
                   period=LABELS[name])


def _checked(db, options, stop, settings, cfg):
    engine.ensure_active(db)
    if stop.is_set():
        raise engine.ModelError("本次整理已取消。")
    if analysis_options(db) != options or ws.preferences(db, cfg) != settings:
        raise engine.ModelError("设置已更改，请按新设置重新整理。")


def _record(db, name, message, day="", closed="", error=False):
    jobs = local(db, "research_runs", {})
    recent = jobs.get(name, {})
    if day:
        recent["date"] = day
    if closed:
        recent["closed"] = closed
    recent.update(status="error" if error else "ok", at=stamp(), message=message,
                  sequence=recent.get("sequence", 0) + 1)
    jobs[name] = recent
    set_local(db, "research_runs", jobs)


def _sources(worker, rows, paths, stop):
    result, notices = {}, []
    for row in rows:
        if row["kind"] != "project" or row["status"] != "active":
            continue
        for value in paths.get(row["id"], []):
            if stop.is_set():
                raise engine.ModelError("整理已暂停。")
            spec = project_sources.Source.model_validate(value)
            try:
                notes = project_sources.scan(spec, stop=stop, allowed_roots=source_roots(worker, spec.host))
                if notes:
                    result.setdefault(row["id"], []).extend(notes)
                else:
                    notices.append(row["title"] + " 中没有可读取的进展文档")
            except ValueError as exc:
                notices.append(row["title"] + " · " + str(exc))
    return result, notices


def _check_evidence(db, messages):
    for msg in messages:
        current = source(db, msg)
        if not research_ai.matches_source(current, msg):
            raise engine.ModelError("对话已更改或移出，请重新整理。")


def _organize(worker, rows, messages, paths, now, produce, stop):
    files, warnings = _sources(worker, rows, paths, stop)
    findings = []
    if messages or files:
        findings = research_ai.extract(messages=messages, files=files, entries=rows, now=now, generate=produce)

    def apply(db):
        if local(db, "research_sources", {}) != paths:
            raise engine.ModelError("取材目录已变更，请重新整理。")
        _check_evidence(db, messages)
        count = ws.apply_findings(db, worker.device, findings, checked_at=now.isoformat(timespec="minutes"))
        detail = f"已更新 {count} 条项目、待办或灵感。" if count else (
            "暂时没有值得新增的项目、待办或灵感。" if messages or files else "暂无可以整理的本人原话或项目文档。"
        )
        return " ".join([detail, *warnings[:3]])
    return apply


def _recommend(worker, rows, settings, today, produce, stop):
    history = [r for r in rows if r["kind"] == "paper"]
    projects = [{k: r.get(k, "") for k in ("id", "title", "body", "keywords")} for r in rows
                if r["kind"] == "project" and r["status"] == "active"]
    existing = {tag for r in history for tag in [r.get("paperKey"), *r.get("aliases", [])] if tag}
    with connect(worker.root) as db:
        deleted = ws.muted(db)
    result = papers.recommend(projects=projects, history=history, existing=existing, topics=settings.topics,
                              count=settings.paperCount, today=today, generate=produce, stop=stop,
                              skip=lambda key: ws.signature("paper", key.lower()) in deleted)

    def apply(db):
        count = 0
        for paper in result["items"]:
            project = paper.get("project", "")
            if project and not any(r["id"] == project for r in projects):
                project = ""
            if ws.import_paper(db, worker.device, paper, project):
                count += 1
        notice = result.get("notice", "")
        return f"新增 {count} 篇论文。" + notice if count else (notice or "本次没有新的匹配论文。")
    return apply


def _weekly(worker, rows, messages, start, end, produce, manual, stop):
    # Only send entries from research projects and explicitly linked materials.
    relevant = [row for row in rows if (row["kind"] == "project" or row.get("project")) and
                (row["status"] != "archived" or start <= datetime.fromtimestamp(row["ts"]).date().isoformat() <= end)]
    old = next((r for r in rows if r["kind"] == "weekly" and r.get("start") == start), None)
    if old and not manual and (old.get("locked") or old["status"] == "archived" or old.get("end") == end):
        return lambda db: "上周已有周报，已保留原稿。"
    key = ws.signature("weekly", start)
    with connect(worker.root) as db:
        if key in ws.muted(db) and not manual:
            return lambda db: "这期周报已经删除。"
    outcome = None
    notice = ""
    if messages or relevant:
        try:
            outcome = research_ai.weekly(entries=relevant, messages=messages, start=start, end=end, generate=produce)
        except engine.ModelError:
            if stop.is_set():
                raise
            outcome = research_ai.weekly(entries=relevant, messages=messages, start=start, end=end, generate=None)
            notice = "Codex 暂不可用，已用本地记录整理。"

    def apply(db):
        _check_evidence(db, messages)
        if not outcome or not outcome.get("body"):
            return "这周暂无可以整理的科研记录。"
        if old:
            ws.item(db, old["id"], old["version"])
        row = dict(old or {}, title=outcome["title"], body=outcome["body"], kind="weekly", status="active",
                   start=start, end=end, refs=outcome.get("refs", []), locked=[], origin="auto")
        if manual:
            ws.restore(db, worker.device, row)
        ws.write(db, worker.device, row)
        return notice or "科研周报已整理好。"
    return apply

def run(worker, name, previous=True, manual=True):
    """Take a short read snapshot. Network/model waits never hold a database lock."""
    stop = worker._pause
    now = datetime.now()
    today = now.date().isoformat()
    start, end = week_window(now.date(), previous)
    try:
        if stop.is_set():
            return
        if name == "organize" and manual:
            with connect(worker.root) as db:
                can_ingest = analysis_options(db).access.history
            if can_ingest:
                worker.history.ingest(stop=stop)
        if stop.is_set():
            return
        with connect(worker.root) as db:
            db.execute("BEGIN")
            settings = ws.preferences(db, worker.cfg)
            options = analysis_options(db)
            paths = local(db, "research_sources", {})
            rows = ws.entries(db)
            if name == "organize" and not options.access.history:
                raise ValueError("请先在「记忆与权限」中允许检索本人历史。")
            messages = []
            if options.access.history and name != "papers":
                period = {} if name == "organize" else {
                    "since": int(datetime.fromisoformat(start).timestamp()),
                    "until": int((datetime.fromisoformat(end) + timedelta(days=1)).timestamp()),
                }
                messages = research_ai.select_messages(db, **period, outcomes=options.outcomes)
            versions = {r["id"]: r["version"] for r in rows}
        if stop.is_set():
            return
        produce = model(worker, name, options, stop)
        if name == "organize":
            apply = _organize(worker, rows, messages, paths, now, produce, stop)
        elif name == "papers":
            apply = _recommend(worker, rows, settings, today, produce, stop)
        else:
            try:
                apply = _weekly(worker, rows, messages, start, end, produce, manual, stop)
            except ValueError as exc:
                if manual:
                    raise
                notice = str(exc)
                apply = lambda db: notice
        with connect(worker.root) as db:
            db.execute("BEGIN IMMEDIATE")
            _checked(db, options, stop, settings, worker.cfg)
            current = {r["id"]: r["version"] for r in ws.entries(db)}
            # Never resurrect an item or write an outdated summary after a sync/edit.
            if any(current.get(k) != v for k, v in versions.items()):
                raise ValueError("整理期间记录有变化，已保留你的修改，请重新整理。")
            detail = apply(db)
            closed = start if name == "weekly" and previous else ""
            _record(db, name, detail, today, closed)
    except Exception as exc:
        if stop.is_set():
            return
        log.warning("Research %s failed (%s)", name, type(exc).__name__)
        detail = str(exc) if type(exc) in (ValueError, engine.ModelError) else "暂时未能完成，请稍后再试。"
        with connect(worker.root) as db:
            db.execute("BEGIN IMMEDIATE")
            if not local(db, "paused", False) and not stop.is_set():
                _record(db, name, detail[:260], error=True)
