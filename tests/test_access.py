"""Permission boundaries for analysis, local memory and native Codex handoff."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import dialogue, engine, history, thinking
from backend.common import connect, put, records, set_local, setup, stamp
from backend.library import publish
from backend.options import Access, Profile, analysis_options
from backend.server import create_app
from backend.tasks import Worker

MINE = "11111111-1111-1111-1111-111111111111"
OTHER = "22222222-2222-2222-2222-222222222222"


class Permissions(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        setup(self.root, "laptop", mobile_host="100.64.0.9", mobile_peer="100.64.0.8")
        self.worker = Worker(self.root)
        self.client = self.connection()
        with connect(self.root) as db:
            publish(
                db,
                dict(
                    id=MINE,
                    title="实验",
                    archived=False,
                    created=stamp(),
                    updated=stamp(),
                    messages=[
                        dict(
                            role="user", id="test", ts=stamp(), text="今天只讨论不同仪器的测量差别。"
                        )
                    ],
                ),
                "laptop",
            )
            mid = next(records(db, "message"))[0]
            self.ref = dict(mid=mid, tid=MINE, title="test", ts=stamp())
            target = dict(
                id="insight:1",
                date=thinking.day(stamp()),
                ts=stamp(),
                title="比较",
                lead="比较两个样本",
                action="",
                refs=[self.ref],
            )
            put(db, target["id"], target, "laptop")
            put(db, "memory:1", dict(**{**target, "id": "memory:1", "lead": "偏好甲方法"}), "laptop")
            put(db, "feedback:memory:1", dict(id="memory:1", vote="agree"), "laptop")
            put(
                db,
                "feedback:insight:1",
                dict(id="insight:1", note="批注乙", vote="disagree"),
                "laptop",
            )

    def connection(self, mobile=False):
        return self.enterContext(
            TestClient(
                create_app(self.worker, mobile=mobile),
                base_url="http://100.64.0.9:18418" if mobile else "http://127.0.0.1:18417",
                client=("100.64.0.8" if mobile else "127.0.0.1", 7349),
                headers={"X-Zhiji": "1"},
            )
        )

    def save(self, access, client=None):
        state = self.client.get("/api/state").json()
        opts = state["analysisOptions"]
        opts["access"] = access.model_dump()
        return (client or self.client).post(
            "/api/prefs", json=dict(state["prefs"], analysisOptions=opts)
        )

    def test_defaults_and_dependencies(self):
        with connect(self.root) as db:
            set_local(db, "analysis_options", dict(tone="直率"))
            self.assertEqual(analysis_options(db).access, Access())
        for bad in (dict(writeMemory=True), dict(keepThreads=True)):
            with self.assertRaises(ValidationError):
                Access(**bad)
        access = Access(
            codexMemory=True, agents=True, keepThreads=True, writeMemory=True, actions=True
        )
        self.assertTrue(self.save(access).is_success)
        with connect(self.root) as db:
            self.assertEqual(analysis_options(db).access, access)
            self.assertNotIn("access", str(list(records(db, "preference"))))

    def test_context_sources_can_be_disabled_independently(self):
        req = dialogue.Request(id="insight:1", text="这次我想换个方向。")
        with connect(self.root) as db:
            options = analysis_options(db)
            for history_on, own, feedback in [
                (True, True, True),
                (False, False, False),
                (True, False, True),
                (False, True, False),
            ]:
                a = Access(history=history_on, ownMemory=own, feedback=feedback)
                options.access = a
                prompt, mapping, _ = dialogue.context(db, req, options)
                self.assertIn(req.text, prompt)
                self.assertEqual("测量差别" in prompt, history_on)
                self.assertEqual(bool(mapping), history_on)
                self.assertEqual("偏好甲方法" in prompt, own)
                self.assertEqual("批注乙" in prompt, feedback)
                prior = thinking.previous(db, access=a)
                self.assertEqual(bool(prior["记忆"]), own)
                self.assertEqual(bool(prior["往期建议"]), feedback)

    def test_no_history_no_background_calls_or_analysis(self):
        self.assertTrue(self.save(Access(history=False)).is_success)
        with (
            patch.object(self.worker, "queue") as q,
            patch.object(self.worker.history, "ingest") as scan,
        ):
            self.worker._start()
            self.assertFalse(any(c.args[0] == "analysis" for c in q.call_args_list))
            self.assertEqual(self.client.post("/api/analyze", json={}).status_code, 409)
            self.worker.analyze()
            scan.assert_not_called()

    def test_only_owned_memory_reaches_the_model(self):
        summary = f"- rollout_summaries/a.md thread_id={MINE}\n  - 一个测试偏好\n  - 密码示例\n  - 其他用户的要求\n- mixed thread_id={MINE} thread_id={OTHER}\n  - 混合记忆\n- thread_id={OTHER}\n  - 他人的事\n- 全局未注明来源"
        self.assertEqual(engine.personal_memory(summary, {MINE}, ["其他用户"]), ["一个测试偏好"])
        self.assertFalse(
            history._visible("id", [("user", "【知己 · 今日洞察】今天关注什么？", 0)], [], 0)
        )

    def test_memory_exclusions_are_case_insensitive(self):
        note = f"- thread_id={MINE}\n  - 保留这条\n  - 忽略 Project-A 的讨论"
        self.assertEqual(engine.personal_memory(note, {MINE}, ["project-a"]), ["保留这条"])

    def test_native_launch_is_explicit_and_desktop_only(self):
        text = "检查当前目录的 A & B 文件 #2，先列出修改方案。"
        endpoint = "/api/codex-open"
        with (
            patch("backend.server.os.startfile", create=True) as start,
            patch.object(self.worker.phone, "permits", return_value=True),
        ):
            self.assertEqual(self.client.post(endpoint, json={"text": text}).status_code, 403)
            mobile = self.connection(True)
            self.assertEqual(self.save(Access(actions=True), mobile).status_code, 403)
            self.assertTrue(self.save(Access(actions=True)).is_success)
            self.assertEqual(mobile.post(endpoint, json={"text": text}).status_code, 403)
            self.assertEqual(self.client.post(endpoint, json={"threadId": OTHER}).status_code, 404)
            start.assert_not_called()
            self.assertTrue(self.client.post(endpoint, json={"text": text}).is_success)
            url = urlsplit(start.call_args.args[0])
            self.assertEqual((url.scheme, url.netloc, url.path), ("codex", "threads", "/new"))
            self.assertEqual(parse_qs(url.query), {"prompt": [text]})
            with connect(self.root) as db:
                set_local(db, "codex_sessions", [dict(id=MINE, title="Example")])
            self.assertTrue(self.client.post(endpoint, json={"threadId": MINE}).is_success)
            start.assert_called_with("codex://threads/" + MINE)

    def test_thread_modes_are_checked_before_sending(self):
        client = engine.Client(self.root)
        with patch.object(client, "call") as call:
            call.return_value = dict(
                thread=dict(id=MINE, ephemeral=True), instructionSources=[], isolatedDynamicTools=True
            )
            client.start_analysis(Profile(), Access())
            params = call.call_args.args[1]
            self.assertTrue(params["ephemeral"] and params["isolatedDynamicTools"])
            self.assertFalse(params["config"]["memories.use_memories"])
            self.assertFalse(params["config"]["memories.generate_memories"])
            call.return_value["instructionSources"] = ["unexpected"]
            with self.assertRaises(engine.ModelError):
                client.start_analysis(Profile(), Access())
            call.return_value = dict(thread=dict(id=MINE, ephemeral=False), instructionSources=[])
            client.start_analysis(
                Profile(),
                Access(
                    agents=True,
                    codexMemory=True,
                    memoryScope="native",
                    keepThreads=True,
                    writeMemory=True,
                    actions=True,
                ),
            )
            cfg = call.call_args.args[1]
            self.assertFalse(cfg["ephemeral"])
            self.assertTrue(
                cfg["config"]["memories.use_memories"] and cfg["config"]["memories.generate_memories"]
            )
            self.assertEqual(cfg["sandbox"], "read-only")
            self.assertFalse(cfg["config"]["features.shell_tool"])
