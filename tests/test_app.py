"""Synthetic data only. No real model, user database or network."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import snapshot, thinking
from backend.common import connect, get, put, setup, stamp
from backend.engine import Client, ModelError
from backend.library import classify, publish
from backend.server import create_app
from backend.tasks import Worker

HEADERS = {"X-Zhiji": "1"}


def thread(tid="a", title="排版比较"):
    return dict(
        id=tid,
        title=title,
        updated=stamp(),
        created=stamp(),
        fingerprint="abc",
        archived=True,
        messages=[
            dict(
                id=tid + "1",
                role="user",
                ts=stamp(),
                text="先比较排版速度，再检查打印效果",
            ),
            dict(id=tid + "2", role="assistant", ts=stamp(), text="我会设计两组实验。"),
        ],
    )


def generated(prompt, schema):
    if schema == thinking.DAILY:
        return dict(
            insights=[
                dict(
                    area="科研",
                    kind="换个角度",
                    title="观察结果",
                    lead="从排版到打印",
                    reason="纸面效果可能变化",
                    action="检查对照",
                    sources=[1],
                )
            ],
            memories=[dict(title="顺序", area="科研", lead="先测速", sources=[1])],
            question=dict(prompt="还差什么证据？", hint="想想误差", sources=[1]),
        )
    return dict(
        title="月度标题",
        lead="<script>window.location=0</script>",
        sections=[dict(title="比较", lead="测试", sources=[1])],
    )


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        setup(
            self.root,
            "laptop",
            owner_names=["排版"],
            exclude_names=["合唱排练"],
            mobile_peer="100.64.0.8",
            peer_url="http://100.64.0.10:18418",
            mobile_host="100.64.0.9",
            mobile_url="http://100.64.0.9:18418",
        )
        self.w = Worker(self.root)
        self.w.history.home = self.root / "empty"
        self.w.queue = lambda job, f, *a: True
        with connect(self.root) as db:
            publish(db, thread(), "laptop")
        self.c = self.enterContext(
            TestClient(
                create_app(self.w),
                base_url="http://127.0.0.1:18417",
                client=("127.0.0.1", 4444),
                headers=HEADERS,
            )
        )
        self.gen = lambda root, prompt, schema: generated(prompt, schema)

    def daily(self):
        return thinking.daily(self.root, "laptop", generate=self.gen)

    def state(self):
        r = self.c.get("/api/state")
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_keep_insights_after_another_daily_edition(self):
        self.daily()
        first = self.state()["insights"][0]

        def another(root, prompt, schema):
            data = generated(prompt, schema)
            data["insights"][0]["title"] = "再看一次"
            return data

        thinking.daily(self.root, "laptop", generate=another)
        view = self.state()
        self.assertEqual({x["title"] for x in view["insights"]}, {first["title"], "再看一次"})
        self.assertNotIn(first["id"], view["days"][0]["keys"])

    def test_classification(self):
        rules = self.w.history.profile
        self.assertEqual(classify("合唱排练与排版", [], rules)[0], "other")
        self.assertEqual(classify("海报排版比较", [], rules)[0], "mine")
        self.assertEqual(classify("海报排版比较", [])[0], "unknown")
        self.assertEqual(classify("今天晚饭", [], rules)[0], "unknown")

    def test_rules_stay_on_device(self):
        import json

        rules = dict(default_name="读者", owner_patterns=["book[-_ ]?club"],
                     exclude_patterns=["晨跑"], memory_exclusions=["示例代号"])
        (self.root / "profile.json").write_text(json.dumps(rules), encoding="utf8")
        worker = Worker(self.root)
        profile = worker.history.profile
        self.assertEqual(classify("Book-Club", [], profile)[0], "mine")
        self.assertEqual(classify("BookClub 晨跑", [], profile)[0], "other")
        self.assertEqual(classify(r"C:/Users/BookClub/document", [], profile)[0], "unknown")
        state = snapshot.state(worker)
        self.assertEqual(state["prefs"]["name"], "读者")
        self.assertNotIn("示例代号", json.dumps(state, ensure_ascii=False))
        self.assertNotIn("owner_patterns", state)
        with connect(self.root) as db:
            put(db, "preference:main", dict(name="小舟"), "laptop")
        self.assertEqual(snapshot.state(worker)["prefs"]["name"], "小舟")

    def test_newer_archive_survives_old_import_with_later_write_time(self):
        with connect(self.root) as db:
            earlier = get(db, "thread:a")
            local_time = earlier["updated"] + 60
            db.execute(
                "INSERT INTO local_threads VALUES (?,?,?,?,?,?,?)",
                ("a", "saved", "新标题", "mine", "科研", local_time, 1),
            )
            put(db, "thread:a", dict(earlier, archived=False), "desktop")
        self.w.history.ingest()
        with connect(self.root) as db:
            item = get(db, "thread:a")
            self.assertEqual(
                (item["title"], item["updated"], item["archived"]), ("新标题", local_time, True)
            )
            seq = db.execute("SELECT max(seq) FROM replica").fetchone()[0]
        self.w.history.ingest()
        with connect(self.root) as db:
            self.assertEqual(seq, db.execute("SELECT max(seq) FROM replica").fetchone()[0])

    def test_evidence_and_ownership(self):
        self.daily()
        current = self.state()
        ref = current["insights"][0]["refs"][0]
        r = self.c.get("/api/messages", params={"tid": ref["tid"], "mid": ref["mid"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["messages"]), 2)
        self.assertEqual(
            self.c.post("/api/identity", json={"ids": ["a"], "owner": "other"}).status_code, 200
        )
        self.assertEqual(self.state()["insights"], [])
        self.assertEqual(self.state()["stats"]["total"], 0)
        self.assertEqual(self.c.get("/api/messages?tid=a").status_code, 404)
        self.assertEqual(self.c.get("/api/search?q=排版").json(), [])

    def test_local_only_other_and_restore(self):
        t = thread("b", "合唱排练")
        with patch("backend.history.iter_threads", side_effect=lambda *a: iter([t])):
            self.w.history.ingest()
            with connect(self.root) as db:
                self.assertIsNone(get(db, "thread:b"))
            self.w.history.assign(["b"], "mine")
            with connect(self.root) as db:
                self.assertIsNotNone(get(db, "thread:b"))
            self.w.history.assign(["b"], "unknown")
            self.w.history.ingest()
            with connect(self.root) as db:
                self.assertIsNone(get(db, "thread:b"))

    def test_feedback_export_answer(self):
        self.daily()
        current = self.state()
        q = current["questions"][0]
        m = current["memories"][0]
        self.assertEqual(
            self.c.post("/api/answer", json=dict(question=q["id"], text="")).status_code, 400
        )
        self.c.post("/api/answer", json=dict(question=q["id"], text="对照组"))
        self.assertEqual(self.state()["questions"][0]["answer"]["text"], "对照组")
        self.c.post("/api/feedback", json=dict(id=m["id"], vote="agree", note="先看精度"))
        self.assertIn("先看精度", (self.root / "memory" / "已确认记忆.md").read_text("utf8"))
        self.c.post("/api/feedback", json=dict(id=m["id"], vote="disagree"))
        self.assertNotIn("先看精度", (self.root / "memory" / "已确认记忆.md").read_text("utf8"))

    def phone(self, address="100.64.0.8", worker=None):
        return self.enterContext(
            TestClient(
                create_app(worker or self.w, mobile=True),
                base_url="http://100.64.0.9:18418",
                client=(address, 6000),
                headers=HEADERS,
            )
        )

    def allow(self, enabled=True):
        return self.c.post("/api/mobile-access", json=dict(enabled=enabled))

    @patch("backend.mobile._tailscale")
    def test_app_connection_must_be_explicitly_pinned_and_revocable(self, lookup):
        phone, ip = "100.64.0.8", "100.64.0.7"
        nodes = {
            "original": dict(UserID=1, ID="phone", TailscaleIPs=[phone]),
            "me": dict(UserID=1, ID="app", HostName="zhiji-android-1234abcd", TailscaleIPs=[ip]),
            "other": dict(UserID=2, ID="other", HostName="zhiji-android-abcd1234", TailscaleIPs=["100.64.0.6"]),
        }
        who = {phone: "phone", ip: "app"}

        def status(*args):
            if args[0] == "status":
                return dict(Self=dict(UserID=1), Peer=nodes)
            return dict(Node=dict(StableID=who[args[-1]], Addresses=[args[-1] + "/32"]))

        lookup.side_effect = status
        route = "/api/mobile-client"
        def authorize(node):
            return self.c.post(route, json=dict(node=node))

        self.assertEqual(authorize("app").status_code, 409)
        self.assertEqual(self.allow().status_code, 200)
        app = self.phone(ip)
        self.assertEqual(app.get("/api/state").status_code, 403)
        self.assertEqual(self.phone().get(route).status_code, 403)
        self.assertEqual(self.phone().post(route, json=dict(node="app")).status_code, 403)
        self.assertEqual(self.c.get(route).json()["candidates"], [
            dict(id="app", name="zhiji-android-1234abcd", ip=ip)])
        self.assertEqual(authorize("other").status_code, 409)
        who[ip] = "reassigned"
        self.assertEqual(authorize("app").status_code, 409)
        who[ip] = "app"
        self.assertEqual(authorize("app").status_code, 200)
        self.assertTrue(app.get("/api/state").json()["mobile"])
        self.assertEqual(self.phone(ip, Worker(self.root)).get("/api/state").status_code, 200)
        self.assertEqual(app.post(route, json=dict(node="")).status_code, 403)
        self.assertEqual(self.c.get(route).json()["approved"]["id"], "app")
        who[ip] = "reassigned"
        self.assertEqual(app.get("/").status_code, 403)
        self.assertEqual(app.get("/api/state").status_code, 401)
        self.assertEqual(self.phone().get("/api/state").status_code, 200)
        who[ip] = "app"
        self.assertEqual(authorize("").status_code, 200)
        self.assertEqual(app.get("/api/state").status_code, 403)
        self.assertEqual(authorize("app").status_code, 200)
        self.assertEqual(self.allow(False).status_code, 200)
        self.assertEqual(self.allow().status_code, 200)
        self.assertEqual(app.get("/api/state").status_code, 403)

    @patch("backend.mobile.node_id", return_value="my-phone")
    def test_fixed_link_works_without_a_cookie_or_code(self, lookup):
        mobile = self.phone()
        self.assertFalse(self.state()["mobileEnabled"])
        self.assertEqual(mobile.get("/api/state").status_code, 401)
        self.assertEqual(self.allow().status_code, 200)
        self.assertTrue(self.state()["mobileEnabled"])
        data = self.c.get("/api/mobile-link").json()
        self.assertEqual(set(data), {"qr", "url"})
        self.assertEqual(data["url"], "http://100.64.0.9:18418")
        self.assertTrue(data["qr"].startswith("data:image/png;"))
        self.assertEqual(data, self.c.get("/api/mobile-link").json())
        for client in (mobile, self.phone(), self.phone(worker=Worker(self.root))):
            response = client.get("/api/state")
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["mobile"])
            self.assertNotIn("set-cookie", response.headers)
            self.assertNotIn("my-phone", response.text)
        self.assertEqual(mobile.get("/api/mobile-link").status_code, 403)
        self.assertEqual(mobile.post("/api/mobile-access", json={"enabled": False}).status_code, 403)
        change = dict(self.state()["prefs"], desktop={"background": False, "startup": False})
        self.assertEqual(mobile.post("/api/prefs", json=change).status_code, 403)
        self.assertEqual(self.allow(False).status_code, 200)
        self.assertEqual(mobile.get("/api/state").status_code, 401)
        self.assertFalse(self.state()["mobileEnabled"])
        self.assertEqual(self.phone(worker=Worker(self.root)).get("/api/state").status_code, 401)

    @patch("backend.mobile.node_id", return_value="my-phone")
    def test_phone_rejects_foreign_device_or_browser_origin(self, lookup):
        self.assertEqual(self.allow().status_code, 200)
        other = self.phone("100.64.0.7")
        self.assertEqual(
            other.get("/api/state", headers={"X-Forwarded-For": "100.64.0.8"}).status_code, 403
        )
        self.assertEqual(other.get("/").status_code, 403)
        self.assertEqual(other.get("/api/export/2026").status_code, 403)
        mobile = self.phone()
        for headers in (
            {"Origin": "https://invalid.example"},
            {"Host": "invalid.example"},
            {"Sec-Fetch-Site": "cross-site"},
            {"X-Zhiji": "0"},
        ):
            self.assertEqual(mobile.get("/api/state", headers=headers).status_code, 403)
        self.assertEqual(mobile.get("/api/state").status_code, 200)
        lookup.return_value = "different-node"
        self.assertEqual(mobile.get("/").status_code, 403)
        self.assertEqual(mobile.get("/api/state").status_code, 401)
        self.assertEqual(self.phone(worker=Worker(self.root)).get("/api/state").status_code, 401)
        lookup.return_value = ""
        self.assertEqual(self.allow().status_code, 409)
        self.assertEqual(mobile.get("/api/state").status_code, 401)

    def test_identity_comes_from_tailscale_and_must_match_address(self):
        from backend.mobile import node_id, address

        with patch("backend.mobile.subprocess.run") as run:
            run.return_value.stdout = b'{"Node":{"StableID":"phone","Addresses":["100.64.0.8/32"]}}'
            self.assertEqual(node_id("100.64.0.8"), "phone")
            self.assertEqual(node_id("100.64.0.7"), "")
            run.return_value.stdout = b"invalid"
            self.assertEqual(node_id("100.64.0.8"), "")
        for ip in ("", "0.0.0.0", "127.0.0.1", "192.168.0.1", None):
            self.assertFalse(address(ip))

    def test_invalid_or_foreign_request(self):
        self.assertEqual(
            self.c.get("/api/state", headers={"Origin": "https://invalid.example"}).status_code, 403
        )
        self.assertEqual(
            self.c.get("/api/state", headers={"Host": "invalid.example"}).status_code, 403
        )
        self.assertEqual(self.c.get("/api/state", headers={"X-Zhiji": "0"}).status_code, 403)
        self.assertEqual(self.c.post("/api/feedback", json={"id": "message:a:123"}).status_code, 400)
        self.assertEqual(self.c.post("/api/analyze", json={"period": "2099-01"}).status_code, 400)

    def test_report_does_not_publish_a_withdrawn_sample(self):
        with connect(self.root) as db:
            b = thread("b")
            b["messages"][0]["text"] = "先比较参数估计的误差再决定是否更换方案"
            publish(db, b, "laptop")
        period = date.today().isoformat()[:7]

        def changed(_root, prompt, schema):
            self.assertIn("更换方案", prompt)
            self.w.history.assign(["b"], "other")
            return generated(prompt, schema)

        with self.assertRaises(ModelError):
            thinking.report(self.root, "laptop", period, changed)
        with connect(self.root) as db:
            self.assertIsNone(get(db, "report:" + period))

    def test_complete_index_is_not_scanned_twice_on_start(self):
        self.w.index(embed=False)
        self.assertTrue(self.w.search.has_unembedded())
        self.assertIsNone(self.w._indexed)
        with patch.object(self.w.search, "has_unembedded", return_value=False):
            self.w.index(embed=False)
        with connect(self.root) as db:
            self.assertEqual(self.w._indexed, self.w._version(db))

    def test_no_database_backup_interface_or_directory(self):
        self.assertNotIn("lastBackup", self.state())
        self.assertEqual(self.c.post("/api/backup", json={}).status_code, 404)
        self.assertFalse((self.root / "backup").exists())

    def test_report_export_and_ownership(self):
        period = date.today().isoformat()[:7]
        thinking.report(self.root, "laptop", period, self.gen)
        snapshot.publish_files(self.root)
        out = self.c.get("/api/export/" + period)
        self.assertEqual(out.status_code, 200)
        self.assertIn("&lt;script&gt;", out.text)
        self.assertNotIn("<script>", out.text)
        self.assertIn("prefers-color-scheme:dark", out.text)
        self.assertIn("@media print", out.text)
        self.assertNotIn("http://", out.text)
        self.assertNotIn("https://", out.text)
        self.assertTrue(list((self.root / "reports").glob("*.html")))
        self.w.history.assign(["a"], "other")
        snapshot.publish_files(self.root)
        self.assertFalse(list((self.root / "reports").glob("*.html")))
        self.assertEqual(self.c.get("/api/export/" + period).status_code, 404)

    def test_invalid_citation_rolls_back_and_preserves_records(self):
        self.daily()
        old = self.state()["days"]

        def unsupported(_root, p, schema):
            response = generated(p, schema)
            response["question"]["sources"] = [9001]
            response["insights"][0]["title"] = "不该保留"
            return response

        with self.assertRaises(ModelError):
            thinking.daily(self.root, "laptop", generate=unsupported)
        self.assertEqual(self.state()["days"], old)
        with connect(self.root) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM replica WHERE kind='insight'").fetchone()[0], 1
            )

    def test_pause_is_local_read_only_and_survives_overwrite(self):
        before = self.state()
        with connect(self.root) as db:
            revision = self.w._version(db)
        self.assertFalse(before["paused"])
        self.assertEqual(self.c.post("/api/pause", json={"enabled": True}).status_code, 200)
        paused = self.c.get("/api/state", params={"since": before["rev"]}).json()
        self.assertTrue(paused["paused"])
        self.assertEqual(paused["stats"], before["stats"])
        self.assertEqual(paused["prefs"], before["prefs"])
        for path in ("analyze", "talk", "talk/temporary", "refresh", "feedback", "prefs", "identity"):
            self.assertEqual(self.c.post("/api/" + path, json={}).status_code, 409, path)
        self.assertEqual(self.c.get("/api/models").status_code, 409)
        with patch.object(self.w.search, "_model") as model:
            self.assertEqual(self.c.get("/api/search", params={"q": "排版"}).status_code, 200)
            model.assert_not_called()
        with connect(self.root) as db:
            self.assertEqual(self.w._version(db), revision)
            put(db, "preference:main", dict(name="小林", enabled=False), "desktop")
        worker = Worker(self.root)
        self.assertTrue(worker.paused)
        with patch.object(worker.search, "warmup") as warm, patch.object(worker, "queue") as queue:
            create_app(worker)
            worker.start()
            self.addCleanup(worker.scheduler.shutdown)
            worker.tick()
            queue.assert_not_called()
            warm.assert_not_called()
            worker.set_paused(False)
            worker.set_paused(False)
            queue.assert_called_once_with("refresh", worker._start)
        self.assertEqual(snapshot.state(worker)["prefs"]["name"], "小林")
        self.assertFalse(Worker(self.root).paused)

    def test_pause_stops_running_analysis_and_blocks_followups(self):
        del self.w.queue
        client = Client(self.root, timeout=0.2, stop=self.w._pause)
        self.w.set_paused(True)
        with self.assertRaisesRegex(ModelError, "暂停"):
            client.wait()
        self.assertFalse(self.w.queue("refresh", self.w.refresh))
        with patch.object(self.w.history, "ingest") as ingest, patch("backend.tasks.engine.analyze") as run:
            self.w.analyze()
            self.w._closed_periods()
            ingest.assert_not_called()
            run.assert_not_called()
        with patch.object(self.w, "queue"), patch.object(self.w.search, "warmup"):
            self.w.set_paused(False)
            with self.assertRaisesRegex(ModelError, "暂停"):
                client.wait()

    def test_pause_during_generation_does_not_publish_the_result(self):
        def pause_before_commit(root, prompt, schema):
            self.w.set_paused(True)
            return generated(prompt, schema)

        with self.assertRaisesRegex(ModelError, "暂停"):
            thinking.daily(self.root, "laptop", generate=pause_before_commit)
        self.assertEqual(self.state()["days"], [])

    def test_custom_interval_uses_latest_success_across_devices(self):
        state = self.state()
        self.assertEqual(state["analysisOptions"]["intervalDays"], 1)
        payload = dict(state["prefs"], time="00:00", enabled=True)
        for bad in (0, -1, 366, 1.5, True):
            r = self.c.post("/api/prefs", json=dict(payload, analysisOptions={"intervalDays": bad}))
            self.assertEqual(r.status_code, 422)
        r = self.c.post("/api/prefs", json=dict(payload, analysisOptions={"intervalDays": 3}))
        self.assertEqual(r.status_code, 200)
        calls = []
        def enqueue(name, *args):
            calls.append(name)
            return True

        self.w.queue = enqueue
        today = date.today()
        with connect(self.root) as db:
            self.assertEqual(get(db, "preference:main"), payload)
            last = (today - timedelta(days=2)).isoformat()
            put(db, "reflection:" + last, dict(date=last, ts=stamp(), keys=[]), "desktop")
        self.w.tick()
        self.assertNotIn("analysis", calls)
        self.assertEqual(self.state()["nextAnalysisDay"], (today + timedelta(days=1)).isoformat())
        self.assertEqual(self.c.post("/api/analyze", json={}).status_code, 200)
        self.assertEqual(calls.count("analysis"), 1)
        with connect(self.root) as db:
            put(db, "reflection:" + last, {}, "desktop", deleted=True)
            last = (today - timedelta(days=3)).isoformat()
            put(db, "reflection:" + last, dict(date=last, ts=stamp(), keys=[]), "desktop")
        self.w.tick()
        self.assertEqual(calls.count("analysis"), 2)
        self.daily()
        self.w.tick()
        self.assertEqual(calls.count("analysis"), 2)
        self.assertEqual(self.state()["nextAnalysisDay"], (today + timedelta(days=3)).isoformat())

    def test_scheduling(self):
        calls = []
        self.w.queue = lambda *args: calls.append(args[0])
        self.w.device = "desktop"
        with connect(self.root) as db:
            put(db, "preference:main", dict(time="00:00", enabled=False), "desktop")
        self.w.tick()
        self.assertCountEqual(calls, ["index"])
        with connect(self.root) as db:
            put(db, "preference:main", dict(time="00:00", enabled=True), "desktop")
        self.w.tick()
        self.assertEqual(calls.count("analysis"), 1)
        self.daily()
        self.w.tick()
        self.assertEqual(calls.count("analysis"), 1)
        with patch("backend.tasks.thinking.daily") as generate:
            self.w.analyze(manual=False)
            generate.assert_not_called()

    def test_daily_result_arriving_during_scan_prevents_duplicate_analysis(self):
        daily = thinking.daily

        def finish(*, stop):
            daily(self.root, "laptop", generate=self.gen)

        with (
            patch.object(self.w.history, "ingest", side_effect=finish),
            patch("backend.tasks.thinking.daily") as generate,
        ):
            self.w.analyze(manual=False)
            generate.assert_not_called()
        self.assertEqual(self.state()["lastAnalysis"]["status"], "ok")

    def test_refresh_status_and_duplicate_requests(self):
        del self.w.queue
        with patch("backend.tasks.threading.Thread") as thread:
            self.assertTrue(self.w.queue("refresh", self.w.refresh))
            run = thread.call_args.kwargs["target"]
        self.assertIn("refresh", self.state()["running"])
        self.assertEqual(self.c.post("/api/refresh").status_code, 409)
        run()
        self.assertNotIn("refresh", self.state()["running"])
        self.assertGreater(self.state()["lastScan"], 0)

    def test_local_refresh(self):
        def run(job, fn):
            self.assertEqual(job, "refresh")
            fn()
            return True

        self.w.queue = run
        with (
            patch.object(self.w.search, "_model", side_effect=AssertionError),
            patch("backend.tasks.thinking.daily", side_effect=AssertionError),
            patch("backend.history.iter_threads", return_value=iter([thread("b")])) as read,
        ):
            self.assertEqual(self.c.post("/api/refresh").status_code, 200)
            self.assertEqual(read.call_args.args[0], self.w.history.home)
        state = self.state()
        self.assertGreater(state["lastScan"], 0)
        self.assertEqual(state["search"]["count"], 2)
        self.assertEqual(state["stats"]["threads"], 2)
        self.assertEqual(state["lastAnalysis"], {})
        self.assertEqual(state["peerUrl"], "http://100.64.0.10:18418")

    def test_local_options_do_not_extend_shared_settings_and_manual_override_is_temporary(self):
        from backend.options import Profile

        state = self.state()
        options = state["analysisOptions"]
        self.assertEqual(options["daily"], {"model": "", "effort": "medium"})
        self.assertTrue(state["desktop"]["background"])
        options.update(count=1, tone="直率", focus="科研", same=False, autoReport=False)
        options["daily"] = dict(model="day-model", effort="low")
        options["report"] = dict(model="report-model", effort="high")
        payload = dict(state["prefs"], analysisOptions=options)
        self.assertEqual(self.c.post("/api/prefs", json=payload).status_code, 200)
        with connect(self.root) as db:
            self.assertEqual(get(db, "preference:main"), state["prefs"])
        self.assertEqual(self.state()["analysisOptions"], options)
        with patch.object(self.w.history, "ingest"), patch("backend.tasks.engine.analyze") as run:
            run.side_effect = lambda root, prompt, schema, **kw: generated(prompt, schema)
            self.w.analyze(profile=Profile(model="once", effort="high"))
            self.assertEqual(run.call_args.kwargs["profile"].model, "once")
            self.assertIn("0 到 1 件事", run.call_args.args[1])
            self.assertIn("优先关注科研", run.call_args.args[1])
            self.w.analyze()
            self.assertEqual(run.call_args.kwargs["profile"].model, "day-model")
            self.w.analyze(date.today().isoformat()[:7])
            self.assertEqual(run.call_args.kwargs["profile"].model, "report-model")
            self.w._closed_periods()
            self.assertEqual(run.call_count, 3)
        self.assertEqual(self.state()["analysisOptions"], options)

    def test_background_and_startup_are_local(self):
        state = self.state()
        desktop = dict(background=False, startup=True)
        payload = dict(state["prefs"], desktop=desktop)
        with patch("backend.options.subprocess.run") as run:
            self.assertEqual(self.c.post("/api/prefs", json=payload).status_code, 200)
            self.assertEqual(run.call_args.args[0][-2:], ["--startup", "window"])
        self.assertFalse(self.state()["desktop"]["background"])
        self.assertNotEqual(state["rev"], self.state()["rev"])
        self.assertEqual(
            self.c.post("/api/prefs", json=dict(payload, analysisOptions={"count": 10})).status_code,
            422,
        )

    def test_preferences_are_limited_to_current_options(self):
        with connect(self.root) as db:
            put(db, "preference:main", dict(name="新称呼", obsolete=True), "laptop")
        options = self.state()["prefs"]
        self.assertEqual(options, dict(name="新称呼", enabled=True, notify=True, time="09:00"))
        options.update(time="13:59", notify=False)
        self.assertEqual(self.c.post("/api/prefs", json=options).status_code, 200)
        self.assertEqual(self.state()["prefs"], options)
        self.assertEqual(
            self.c.post("/api/prefs", json=dict(options, obsolete=True)).status_code, 422
        )

    def test_local_database_changes_update_files_and_index_while_running(self):
        self.w.index()
        self.daily()
        period = date.today().isoformat()[:7]
        report = thinking.report(self.root, "laptop", period, self.gen)
        report_path = self.root / "reports" / f"知己-{period}.html"
        memory_path = self.root / "memory" / "已确认记忆.md"
        memory = self.state()["memories"][0]
        with connect(self.root) as db:
            publish(db, thread("b"), "laptop")
            put(db, "feedback:" + memory["id"], dict(vote="agree", note="新记录"), "laptop")
        self.assertEqual(self.state()["stats"]["threads"], 2)
        self.assertFalse(report_path.exists())
        calls = []

        def run(job, fn, *args):
            calls.append(job)
            fn(*args)

        self.w.queue = run
        with patch.object(self.w.history, "ingest", side_effect=AssertionError):
            self.w.tick()
            self.w.tick()
            self.assertEqual(calls, ["index"])
            self.assertTrue(report_path.exists())
            self.assertIn("新记录", memory_path.read_text("utf8"))
            self.assertEqual(self.w.search.status()["count"], 2)
            with connect(self.root) as db:
                put(db, report, {}, "laptop", deleted=True)
                put(db, "feedback:" + memory["id"], {}, "laptop", deleted=True)
                put(db, "thread:b", {}, "laptop", deleted=True)
            self.w.tick()
            self.assertFalse(report_path.exists())
            self.assertNotIn("新记录", memory_path.read_text("utf8"))
            self.assertEqual(self.w.search.status()["count"], 1)


if __name__ == "__main__":
    unittest.main()
