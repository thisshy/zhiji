"""Local Codex imports, daily analysis and search maintenance."""

from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timedelta
from functools import partial

from apscheduler.schedulers.background import BackgroundScheduler

from . import dialogue, engine, snapshot, thinking
from .common import ROOT, config, connect, get, init_db, local, prefs, set_local, stamp
from .library import Library, facts
from .mobile import PhoneAccess
from .options import analysis_options
from .retrieval import SearchIndex

log = logging.getLogger("zhiji")


class Worker:
    def __init__(self, root=ROOT):
        self.root = root
        self.cfg = config(root)
        self.device = self.cfg["device"]
        self.running = {}
        self.talk_status = {}
        self.temporary_lock = threading.Lock()
        self._lock = threading.Lock()
        self._index = threading.Lock()
        self._indexed = None
        self._documents_version = None
        self.notify = lambda message: None
        self.scheduler = BackgroundScheduler(timezone="Asia/Shanghai", daemon=True)
        init_db(root)
        self.phone = PhoneAccess(root, self.cfg)
        self.history = Library(root, self.device)
        self.search = SearchIndex(root / "data" / "search.db", root / "app" / "models")

    def start(self):
        self.scheduler.add_job(self.tick, "interval", seconds=45, max_instances=1, coalesce=True)
        self.scheduler.start()
        self.queue("refresh", self._start)

    def _start(self):
        try:
            with connect(self.root) as db:
                enabled = analysis_options(db).access.history
            if enabled:
                self.refresh()
        finally:
            self.tick()

    def queue(self, name, fn, *args):
        with self._lock:
            if name in self.running:
                return False
            self.running[name] = stamp()

        def run():
            try:
                fn(*args)
            except Exception as exc:
                log.warning("%s failed (%s)", name, type(exc).__name__)
                if name == "analysis":
                    self.progress("error", "分析中断，请稍后重试。")
            finally:
                with self._lock:
                    self.running.pop(name, None)

        threading.Thread(target=run, name="zhiji-" + name, daemon=True).start()
        return True

    @staticmethod
    def _version(db):
        return db.execute("SELECT coalesce(max(seq),0) FROM replica").fetchone()[0]

    def index(self, *, embed=True):
        with self._index:
            # Read text and its version together. Writes during indexing stay visible to the next tick.
            with connect(self.root) as db:
                db.execute("BEGIN")
                version = self._version(db)
                # Stars, new discussions and read receipts do not change the text index.
                docs_version = db.execute(
                    "SELECT max(seq) FROM replica WHERE kind IN ('thread','message','identity')"
                ).fetchone()[0]
                unchanged = docs_version == self._documents_version and self._indexed is not None
                if not unchanged:
                    docs = facts(db)
            snapshot.publish_files(self.root)
            if unchanged:
                self._indexed = version
                return
            self.search.prune({d["id"] for d in docs})
            self.search.index(docs, embed=embed)
            # A warm restart with all embeddings present needs only one pass over the history.
            self._documents_version = docs_version
            self._indexed = version if embed or not self.search.has_unembedded() else None

    def refresh(self):
        """Read local history and update text and files without running a model."""
        self.history.ingest()
        self.index(embed=False)

    def reply(self, request):
        self.talk_status = dict(id=request.id, status="working")
        try:
            dialogue.reply(self.root, self.device, request)
        except engine.ModelError as exc:
            self.talk_status = dict(id=request.id, status="error", message=str(exc))
        except Exception:
            self.talk_status = dict(
                id=request.id, status="error", message="这次没收到回复，你写的内容还在。"
            )
            raise
        else:
            self.talk_status = dict(id=request.id, status="done")

    def progress(self, status, message, period=""):
        with connect(self.root) as db:
            set_local(db, "analysis", dict(status=status, message=message, at=stamp(), period=period))

    def tick(self):
        now = datetime.now()
        today = now.date().isoformat()
        with connect(self.root) as db:
            version = self._version(db)
            p = prefs(db)
            earlier = local(db, "last_try", {})
            done = get(db, "reflection:" + today)
            history_enabled = analysis_options(db).access.history

        if version != self._indexed:
            self.queue("index", self.index)
        if (
            "analysis" in self.running
            or not p["enabled"]
            or not history_enabled
            or now.strftime("%H:%M") < p["time"]
            or done
        ):
            return
        if earlier.get("date") == today and (earlier["count"] >= 2 or stamp() - earlier["at"] < 3600):
            return
        self.queue("analysis", self.analyze, "", False)

    def analyze(self, period="", manual=True, profile=None):
        today = date.today().isoformat()
        if not manual:
            with connect(self.root) as db:
                if get(db, "reflection:" + today):
                    return
        self.progress("working", "正在整理最近对话…", period)
        try:
            with connect(self.root) as db:
                if not analysis_options(db).access.history:
                    raise engine.ModelError(
                        "已关闭历史取材。请在「记忆与权限」开启本人历史后再分析。"
                    )
            self.history.ingest()
            if not manual:
                with connect(self.root) as db:
                    if get(db, "reflection:" + today):
                        set_local(
                            db,
                            "analysis",
                            dict(
                                status="ok", message="今天的内容已生成。", at=stamp(), period=period
                            ),
                        )
                        return
                    earlier = local(db, "last_try", {})
                    count = earlier["count"] if earlier.get("date") == today else 0
                    set_local(db, "last_try", dict(date=today, count=count + 1, at=stamp()))
            self.progress("working", "Codex 正在比对历史片段…", period)
            with connect(self.root) as db:
                options = analysis_options(db)
            produce = partial(
                engine.analyze,
                access=options.access,
                profile=profile or options.for_run(period),
                period=period,
            )
            if period:
                thinking.report(self.root, self.device, period, generate=produce, options=options)
            else:
                counts = thinking.daily(
                    self.root, self.device, today, self.search, generate=produce, options=options
                )
            self.progress("ok", "回顾已生成。" if period else "今天的内容已更新。", period)
            snapshot.publish_files(self.root)
            with connect(self.root) as db:
                notify = prefs(db)["notify"]
            if notify and not manual and not period and any(counts.values()):
                self.notify("今天的知己已准备好，点开看看。")
            if not period and not manual and options.autoReport:
                self._closed_periods()
        except engine.ModelError as e:
            self.progress("error", str(e), period)
        finally:
            self.queue("index", self.index)

    def _closed_periods(self):
        now = date.today()
        previous = now.replace(day=1) - timedelta(days=1)
        targets = [previous.strftime("%Y-%m")]
        if now.month == 1:
            targets.append(str(previous.year))
        for period in targets:
            with connect(self.root) as db:
                options = analysis_options(db)
                if not options.autoReport or not options.access.history:
                    return
                prior = get(db, "report:" + period)
                if prior and prior.get("end") == thinking.period_dates(period)[1]:
                    continue
            try:
                produce = partial(
                    engine.analyze,
                    access=options.access,
                    profile=options.for_run(period),
                    period=period,
                )
                thinking.report(self.root, self.device, period, generate=produce, options=options)
                snapshot.publish_files(self.root)
            except engine.ModelError:
                log.info("Report deferred: %s", period)
