"""Integration checks on disposable stores. No live account, remote host, or model."""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend import research, workspace as ws
from backend.common import connect, get, put, set_local, setup, stamp
from backend.engine import ModelError
from backend.library import publish
from backend.options import AnalysisOptions
from backend.server import create_app
from backend.tasks import Worker


API = "/api/research"
HEADERS = {"X-Zhiji": "1"}


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        setup(self.root, "desktop", mobile_peer="100.64.0.8", mobile_host="100.64.0.9")
        self.w = Worker(self.root)
        self.w.history.home = self.root / "empty"
        self.w.queue = Mock(return_value=True)
        self.w.search.warmup = Mock()
        self.w.notify = Mock()
        self.c = self.enterContext(TestClient(create_app(self.w), base_url="http://127.0.0.1:18417",
                                               client=("127.0.0.1", 4545), headers=HEADERS))
        ts = stamp() - 3
        with connect(self.root) as db:
            publish(db, dict(
                id="thermo", created=ts, updated=ts, title="实验进度", archived=False,
                messages=[dict(id="1", text="温度漂移实验已做完第一批，安排复测。", ts=ts, role="user")],
            ), self.w.device)

    def post(self, route, **kwargs):
        res = self.c.post(API + "/" + route, json=kwargs)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def desk(self):
        response = self.c.get(API)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_poll_detects_fast_jobs_and_hides_source_paths(self):
        rev = self.c.get("/api/state").json()["rev"]
        with connect(self.root) as db:
            set_local(db, "research_sources", {"desk:a": [{"path": "private-demo-directory"}]})
        for _ in range(2):
            with connect(self.root) as db:
                research._record(db, "organize", "没有新记录")
            result = self.c.get("/api/state?since=" + rev)
            self.assertNotIn("private-demo-directory", result.text)
            self.assertNotEqual(result.json()["rev"], rev)
            rev = result.json()["rev"]
            self.assertTrue(self.c.get("/api/state?since=" + rev).json()["unchanged"])

    def item(self, kind):
        row, = [r for r in self.desk()["entries"] if r["kind"] == kind]
        return row

    def change(self, item, action, **kwargs):
        return self.post("change", id=item["id"], action=action, version=item["version"], **kwargs)

    def organize(self, *, projects=(), tasks=(), ideas=()):
        result = dict(projects=list(projects), tasks=list(tasks), ideas=list(ideas))
        with patch("backend.engine.analyze", return_value=result):
            research.run(self.w, "organize", manual=False)
        job = self.desk()["jobs"]["organize"]
        self.assertNotEqual(job["status"], "error", job)

    def test_auto_link_repeat_and_manual_override(self):
        p = dict(id="", title="温度漂移", progress="第一批", body="最早的目标", sources=[1])
        t = dict(id="", title="复测", project="温度漂移", sources=[1])
        self.organize(projects=[p], tasks=[t])
        first = self.item("project")
        self.assertEqual(self.item("task")["project"], first["id"])
        self.organize(projects=[p], tasks=[t])
        self.assertEqual(self.item("project")["id"], first["id"])
        self.assertEqual(self.item("task")["project"], first["id"])
        edit = self.post("save", id=first["id"], kind="project", title="温度校准",
                         body="我修正过的目标", progress="第一批")
        self.organize(projects=[dict(p, progress="复测中")])
        current = self.item("project")
        self.assertEqual(current["title"], "温度校准")
        self.assertEqual(current["body"], "我修正过的目标")
        self.assertEqual(current["progress"], "复测中")
        self.assertEqual(self.c.post(API + "/change", json=dict(
            id=current["id"], version=edit["version"], action="delete")).status_code, 409)

    def test_deletion_suppresses_reworded_old_evidence_but_preserves_related_notes(self):
        p = dict(id="", title="温度漂移", sources=[1])
        self.organize(projects=[p])
        project = self.item("project")
        self.post("save", kind="idea", title="换一支探头", project=project["id"])
        self.change(project, "delete")
        self.organize(projects=[dict(p, title="另一个标题")])
        self.assertEqual([r["kind"] for r in self.desk()["entries"]], ["idea"])
        self.assertFalse(self.item("idea")["project"])
        with connect(self.root) as db:
            self.assertTrue(get(db, "thread:thermo"))
            self.assertTrue(ws.muted(db))
        restored = self.post("save", kind="project", title="温度漂移")
        self.assertEqual(self.item("project")["id"], restored["id"])

    def test_merge_relinks_dependents_and_archive_survives_next_organize(self):
        source = self.post("save", kind="project", title="探头测量", progress="测试了三支探头")
        target = self.post("save", kind="project", title="温度校准", body="估算长期漂移")
        self.post("save", kind="task", title="准备第二轮", project=source["id"])
        with connect(self.root) as db:
            set_local(db, "research_sources", {source["id"]: [dict(kind="local", path="placeholder")]})
        self.change(source, "merge", target=target["id"])
        project = self.item("project")
        self.assertEqual(project["progress"], "测试了三支探头")
        self.assertEqual(project["body"], "估算长期漂移")
        self.assertEqual(self.item("task")["project"], target["id"])
        self.assertEqual(list(self.desk()["sources"]), [target["id"]])
        self.change(project, "archive")
        with patch("backend.project_sources.scan") as scan:
            self.organize(projects=[dict(id="", title=source["title"], sources=[1])])
            scan.assert_not_called()
        self.assertEqual(self.item("project")["status"], "archived")
        self.change(self.item("project"), "resume")
        self.assertEqual(self.item("project")["status"], "active")

    def test_completion_suggestion_does_not_change_task_or_survive_dismissal(self):
        self.post("save", kind="task", title="做第一批对照", priority="high")
        suggestion = dict(id="1", title="另一个标题", priority="low", sources=[1], suggestDone=True)
        self.organize(tasks=[suggestion])
        pending = self.item("task")
        self.assertTrue(pending["suggestDone"])
        self.assertEqual((pending["status"], pending["title"], pending["priority"]),
                         ("active", "做第一批对照", "high"))
        self.change(pending, "dismiss")
        self.organize(tasks=[suggestion])
        self.assertFalse(self.item("task")["suggestDone"])
        self.change(self.item("task"), "done")
        self.organize(tasks=[suggestion])
        self.assertEqual(self.item("task")["status"], "done")

    def test_reminders_once_per_occurrence_and_deferral(self):
        due = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=2)
        time = due.isoformat(timespec="minutes")
        task = self.post("save", kind="task", title="接收探头", due=time, remind=time)
        research.send_reminders(self.w, due - timedelta(minutes=1))
        self.w.notify.assert_not_called()
        research.send_reminders(self.w, due)
        research.send_reminders(self.w, due + timedelta(minutes=1))
        self.w.notify.assert_called_once()
        later = self.change(task, "later")
        self.assertGreater(later["remind"], time)
        self.assertEqual(later["due"], later["remind"])
        research.send_reminders(self.w, due)
        self.assertEqual(self.w.notify.call_count, 1)
        new_time = datetime.fromisoformat(later["remind"])
        research.send_reminders(self.w, new_time)
        research.send_reminders(self.w, new_time)
        self.assertEqual(self.w.notify.call_count, 2)

    def test_private_reassignment_removes_generated_data_and_preserves_manual_fields(self):
        project = self.post("save", kind="project", title="我的课题", body="这是本人记录")
        self.organize(projects=[dict(id="1", title="模型修改", progress="外来结果", sources=[1])],
                      ideas=[dict(id="", title="来自对话的设想", sources=[1])])
        self.assertEqual(self.item("project")["progress"], "外来结果")
        self.assertTrue(self.item("idea")["refs"])
        self.w.history.assign(["thermo"], "other")
        after, = self.desk()["entries"]
        self.assertEqual(after["id"], project["id"])
        self.assertEqual(after["body"], project["body"])
        self.assertNotIn("外来结果", str(after))
        self.assertFalse(after["refs"])

    def test_unlink_disappearing_project_and_keep_recurring_tasks(self):
        self.organize(projects=[dict(id="", title="温度漂移", progress="新结果", sources=[1])])
        project = self.item("project")
        for date in ("2027-01-03", "2027-01-10"):
            self.post("save", kind="task", title="组会", project=project["id"], due=date + "T15:00")
        self.w.history.assign(["thermo"], "other")
        rows = self.desk()["entries"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(not r.get("project") and r["title"] == "组会" for r in rows))

    def test_capture_is_a_preview_and_no_network_needed(self):
        self.post("save", kind="project", title="温度漂移")
        with patch("backend.engine.analyze") as model:
            proposal = self.post("capture", text="明天下午三点和导师检查温度漂移")
            model.assert_not_called()
        self.assertEqual(proposal["project"], self.item("project")["id"])
        self.assertEqual(proposal["kind"], "task")
        self.assertEqual(len(self.desk()["entries"]), 1)
        self.post("save", **proposal)
        self.assertTrue(self.item("task")["due"].endswith("T15:00"))

    def test_source_edit_during_generation_rejects_stale_project(self):
        def changed(*args, **kwargs):
            with connect(self.root) as db:
                key, = db.execute("SELECT k FROM replica WHERE kind='message'").fetchone()
                put(db, key, dict(get(db, key), text="这些是别人的实验。"), "desktop")
            return dict(projects=[dict(id="", title="旧对话", sources=[1])], tasks=[], ideas=[])

        with patch("backend.engine.analyze", side_effect=changed):
            research.run(self.w, "organize", manual=False)
        desk = self.desk()
        self.assertEqual(desk["jobs"]["organize"]["status"], "error")
        self.assertFalse(desk["entries"])

    def test_same_paper_imported_by_another_identifier_is_rejected(self):
        article = dict(title="Synthetic article", paperKey="arxiv:2601.12345", aliases=["doi:10.1000/test"])
        same = dict(title="Another title", paperKey=article["aliases"][0])
        with patch("backend.papers.fetch_one", side_effect=[article, same]):
            self.post("paper", value="2601.12345")
            status = self.c.post(API + "/paper", json=dict(value=same["paperKey"])).status_code
        self.assertEqual(status, 409)
        self.assertEqual(self.item("paper")["title"], article["title"])

    def mobile(self):
        return self.enterContext(TestClient(create_app(self.w, mobile=True), headers=HEADERS,
                                            base_url="http://100.64.0.9:18418", client=("100.64.0.8", 5432)))

    def test_mobile_research_uses_selected_computer_without_exposing_paths(self):
        mobile = self.mobile()
        self.w.cfg["research_hosts"] = {"private-host": ["/private-root"]}
        with connect(self.root) as db:
            project = ws.write(db, "desktop", dict(kind="project", title="电脑上的项目", files=["private-note.md"]))
            set_local(db, "research_sources", {project["id"]: [{"path": "/private-root"}]})
        with patch.object(self.w.phone, "permits", return_value=False):
            self.assertEqual(mobile.get(API).status_code, 401)
            self.assertEqual(mobile.post(API + "/save", json=dict(kind="task", title="未授权")).status_code, 401)
        with patch.object(self.w.phone, "permits", return_value=True):
            state = mobile.get("/api/state")
            self.assertTrue(state.json()["researchAvailable"])
            self.assertNotIn("电脑上的项目", state.text)
            board = mobile.get(API)
            self.assertEqual(board.json()["entries"][0]["title"], "电脑上的项目")
            self.assertNotIn("private-", board.text)
            for route in ("source", "visit"):
                self.assertIn(mobile.post(API + "/" + route, json={}).status_code, (403, 404, 405))
            task = mobile.post(API + "/save", json=dict(kind="task", title="手机待办", project=project["id"])).json()
            self.assertEqual(self.item("task")["title"], "手机待办")
            self.assertEqual(mobile.post(API + "/change", json=dict(id=task["id"], action="done",
                                                                    version=task["version"])).status_code, 200)
            self.assertEqual(self.item("task")["status"], "done")
            edit = mobile.post(API + "/save", json=dict(id=project["id"], kind="project", title="新题目"))
            self.assertEqual(edit.status_code, 200)
            self.assertNotIn("private-", edit.text)
            self.assertIn("private-note.md", self.item("project")["files"])
            self.assertEqual(mobile.post(API + "/capture", json={"text": "周五改图"}).status_code, 200)
            self.assertEqual(self.item("project")["title"], "新题目")

    def test_weekly_export_checks_authorization_kind_and_pause(self):
        mobile = self.mobile()
        note = self.post("save", kind="note", title="电脑上的备忘")
        with connect(self.root) as db:
            week = ws.write(db, "desktop", dict(kind="weekly", start="2026-01-05", end="2026-01-11",
                                                 title="科研周报", body="本周进展\n• 完成测试"))
        key = "/api/export/weekly/" + week["id"].removeprefix("desk:")
        with patch.object(self.w.phone, "permits", return_value=False):
            self.assertEqual(mobile.get(key).status_code, 401)
        self.w.set_paused(True)
        with patch.object(self.w.phone, "permits", return_value=True):
            self.assertEqual(len(mobile.get(API).json()["entries"]), 2)
            self.assertEqual(mobile.get("/api/export/weekly/" + note["id"][5:]).status_code, 404)
            result = mobile.get(key)
            self.assertTrue(result.headers["content-type"].startswith("text/markdown"))
            self.assertIn("## 本周进展\n- 完成测试", result.text)
            for client in (mobile, self.c):
                for route, body in (("save", dict(kind="task", title="暂停期间")),
                                    ("run", dict(name="organize")), ("capture", dict(text="临时输入"))):
                    self.assertEqual(client.post(API + "/" + route, json=body).status_code, 409)
        self.assertEqual(len(self.desk()["entries"]), 2)
        self.w.queue.assert_not_called()

    def test_weekly_fallback_and_no_duplicate_or_silent_revival(self):
        today = datetime.now().date()
        start, end = research.week_window(today, False)
        self.post("save", kind="project", title="测试项目", progress="校准完成")
        with patch("backend.engine.analyze", side_effect=ModelError("暂时不可用")) as model:
            research.run(self.w, "weekly", previous=False)
            report = self.item("weekly")
            self.assertEqual((report["start"], report["end"]), (start, end))
            self.assertIn("校准完成", report["body"])
            research.run(self.w, "weekly", previous=False, manual=False)
            self.assertEqual(self.item("weekly")["id"], report["id"])
            self.change(report, "delete")
            research.run(self.w, "weekly", previous=False, manual=False)
            self.assertEqual(model.call_count, 1)
        self.assertFalse(any(r["kind"] == "weekly" for r in self.desk()["entries"]))

    def test_manual_weekly_regeneration_resurfaces_archived_draft(self):
        self.post("save", kind="project", title="测试项目", progress="测试结束")
        with patch("backend.engine.analyze", side_effect=ModelError("离线")):
            research.run(self.w, "weekly", previous=False)
            first = self.item("weekly")
            self.change(first, "archive")
            research.run(self.w, "weekly", previous=False, manual=False)
            self.assertEqual(self.item("weekly")["status"], "archived")
            research.run(self.w, "weekly", previous=False)
        current = self.item("weekly")
        self.assertEqual((current["id"], current["status"]), (first["id"], "active"))

    def test_independent_intervals_and_closed_week(self):
        now = datetime(2025, 12, 29, 9, 0)
        settings = ws.Settings()
        prefs = {"time": "09:00", "enabled": True}
        options = AnalysisOptions(intervalDays=3)
        runs = {"organize": dict(date="2025-12-28")}
        self.assertEqual(research.due_jobs(now, settings, prefs, options, runs), "papers")
        runs["papers"] = dict(date="2025-12-29")
        self.assertEqual(research.due_jobs(now, settings, prefs, options, runs), "weekly")
        runs["weekly"] = dict(date="2025-12-29", closed="2025-12-22")
        self.assertFalse(research.due_jobs(now, settings, prefs, options, runs))
        self.assertEqual(research.due_jobs(now + timedelta(days=2), settings, prefs, options, runs), "organize")
        self.assertEqual(research.due_jobs(now + timedelta(days=2), settings, dict(prefs, enabled=False),
                                           options, runs), "papers")
