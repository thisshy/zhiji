"""In-process HTTP requests, temporary stores and synthetic messages only."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.common import connect, put, setup
from backend.library import publish
from backend.retrieval import SearchIndex
from backend.server import create_app
from backend.tasks import Worker

MIDNIGHT = int(datetime(2026, 5, 1).timestamp())


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        setup(self.root, "desktop")
        self.worker = Worker(self.root)
        self.client = self.enterContext(
            TestClient(
                create_app(self.worker),
                base_url="http://127.0.0.1:18417",
                client=("127.0.0.1", 2000),
                headers={"X-Zhiji": "1"},
            )
        )

    def add(self, tid, title, turns):
        messages = [
            {"id": str(i), "role": role, "text": text, "ts": MIDNIGHT + offset}
            for i, (offset, role, text) in enumerate(turns)
        ]
        thread = {
            "id": tid,
            "title": title,
            "messages": messages,
            "archived": True,
            "created": messages[0]["ts"],
            "updated": messages[-1]["ts"],
        }
        with connect(self.root) as db:
            publish(db, thread, "desktop")

    def read(self, path, **params):
        response = self.client.get("/api/" + path, params=params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_local_dates_counts_and_opening(self):
        self.add(
            "a",
            "研究",
            [
                (-1, "user", "昨天的想法"),
                (0, "assistant", "昨天的回答"),
                (1, "user", "继续吧"),
                (1, "user", "看看接下来的实验设计"),
                (1, "user", "还有新的方案"),
            ],
        )
        self.add("b", "跨天", [(20, "assistant", "只有回复")])
        self.add("c", "跳过", [(0, "tool", "不能显示")])
        self.assertEqual(
            self.read("activity")["days"],
            [
                {"date": "2026-04-30", "count": 1, "threads": 1},
                {"date": "2026-05-01", "count": 5, "threads": 2},
            ],
        )
        b, a = self.read("activity", date="2026-05-01")["items"]
        self.assertEqual((a["count"], a["text"]), (4, "看看接下来的实验设计"))
        self.assertEqual((b["count"], b["role"]), (1, "assistant"))
        page = self.read("messages", tid=a["tid"], mid=a["mid"])
        self.assertEqual(page["messages"][3]["id"], a["mid"])
        self.assertEqual(self.read("activity", date="2026-05-03"), {"items": []})
        for bad in ("2026-02-29", "20260501", "2026-04"):
            self.assertEqual(self.client.get("/api/activity", params={"date": bad}).status_code, 400)

    def test_title_full_text_role_and_distinct_threads(self):
        self.add("a", "MX-01 项目", [(0, "user", "最早的问题")])
        self.add("b", "对照", [(1, "assistant", "开头" * 800 + "Mx-01 目标")])
        self.add("c", "长对话", [(i, "user", f"MX-01 第 {i} 项") for i in range(20, 65)])
        with patch.object(self.worker.search, "search", side_effect=AssertionError):
            hits = self.read("search", q="mx-01", mode="exact")
            self.assertEqual([h["tid"] for h in hits], ["a", "c", "b"])
            self.assertEqual([h["match"] for h in hits], ["title", "text", "text"])
            self.assertIn("64", hits[1]["text"])
            self.assertIn("Mx-01", hits[2]["text"])
            self.assertEqual(self.read("search", q="MX-01", role="assistant"), [hits[2]])
            self.assertEqual(self.read("search", q="MX-01", mode="exact", role="user"), hits[:2])
            self.assertEqual(self.read("search", q=""), [])

    def test_literal_history_across_months_and_owners(self):
        self.add("a", "只搜内容", [(-1, "user", "Mint 早期"), (1, "assistant", "MINT 回答")])
        self.add("b", "后续", [(i, "user", f"MINT 第 {i} 项") for i in range(30)])
        self.add("c", "MINT", [(0, "user", "只有标题符合")])
        self.add("d", "其他", [(0, "user", "MINT 其他")])
        with connect(self.root) as db:
            put(db, "identity:d", {"owner": "other"}, "desktop")
        first = self.read("trail", q="mint")
        self.assertEqual((first["total"], first["threads"], len(first["items"])), (31, 2, 25))
        self.assertEqual(first["months"], {"2026-04": 1, "2026-05": 30})
        self.assertEqual(first["items"][0]["text"], "Mint 早期")
        last = self.read("trail", q="MINT", newest=True, month="2026-05", offset=25)
        self.assertEqual((last["total"], last["threads"], len(last["items"])), (30, 1, 5))
        self.assertEqual(last["items"][-1]["text"], "MINT 第 0 项")
        self.assertEqual(self.read("trail", q=" ")["total"], 0)

    def test_excerpts_and_in_thread_find_respect_ownership(self):
        self.add("a", "上下文", [(0, "user", "印刷品  MX"), (1, "assistant", "mx" * 110)])
        ids = [m["id"] for m in self.read("messages", tid="a")["messages"]]
        self.assertEqual(ids, self.read("messages/find", tid="a", q="mX"))
        self.assertEqual(self.read("messages/find", tid="a", q=""), [])
        payload = {"ids": [*ids, "thread:a", "message:a:absent"]}
        excerpts = self.client.post("/api/excerpts", json=payload).json()
        self.assertEqual(set(excerpts), set(ids))
        self.assertEqual(excerpts[ids[0]], dict(role="user", text="印刷品 MX"))
        self.assertEqual(len(excerpts[ids[1]]["text"]), 151)
        with connect(self.root) as db:
            put(db, "identity:a", {"owner": "unknown"}, "desktop")
        self.assertEqual(self.read("messages/find", tid="a", q="MX"), [])
        self.assertEqual(self.client.post("/api/excerpts", json=payload).json(), {})
        self.assertEqual(self.read("trail", q="印刷品")["total"], 0)
        self.assertEqual(self.client.post("/api/excerpts", json={"ids": ids * 14}).status_code, 422)

    def test_state_poll_does_not_lose_changes(self):
        self.add("a", "第一条", [(1, "user", "天气")])
        first = self.read("state")
        self.assertEqual(self.read("state", since=first["rev"]), {"unchanged": True})
        with connect(self.root) as db:
            put(db, "identity:a", {"owner": "other"}, "desktop")
        changed = self.read("state", since=first["rev"])
        self.assertEqual(changed["stats"]["threads"], 0)
        self.assertNotEqual(changed["libraryRev"], first["libraryRev"])
        self.worker.running["analysis"] = 7
        self.assertEqual(self.read("state", since=changed["rev"])["running"], {"analysis": 7})

    def test_smart_matches_and_expired_index(self):
        self.add("a", "计划", [(0, "user", "重新安排验证流程")])
        self.add("b", "确认", [(1, "assistant", "验证任务的近期安排")])
        self.add("c", "备忘", [(2, "user", "修改计划")])
        self.add("d", "留存", [(3, "user", "其他内容")])
        c = self.read("messages", tid="c")["messages"][0]
        with patch.object(self.worker.search, "search", return_value=[c["id"], c["id"]]):
            self.assertEqual(self.read("search", q="安排 验证", mode="exact"), [])
            hits = self.read("search", q="安排 验证")
            self.assertEqual([x["tid"] for x in hits], ["b", "a", "c"])
            self.assertTrue(all(x["match"] == "semantic" for x in hits))
            with connect(self.root) as db:
                put(db, "identity:a", {"owner": "unknown"}, "desktop")
                put(db, "thread:b", {}, "desktop", deleted=True)
                put(db, "identity:c", {"owner": "other"}, "desktop")
            self.assertEqual(self.read("search", q="安排 验证"), [])
            self.assertEqual(self.read("search", q="计划"), [])
            self.assertEqual(self.read("activity")["days"][0]["count"], 1)
            self.assertEqual(
                [item["tid"] for item in self.read("activity", date="2026-05-01")["items"]], ["d"]
            )
            self.assertEqual(self.client.get("/api/messages?tid=c").status_code, 404)

    def test_paging_and_tombstones(self):
        self.add("a", "翻页", [(0, "user", f"内容 {i}") for i in range(60)])
        first = self.read("messages", tid="a", before=20)["messages"]
        self.assertEqual(first[0]["ordinal"], 0)
        mid = first[-1]["id"]
        page = self.read("messages", tid="a", mid=mid)
        self.assertEqual((page["begin"], page["end"], page["total"]), (14, 25, 60))
        self.assertEqual(self.read("messages", tid="a", after=25)["messages"][0]["ordinal"], 25)
        with connect(self.root) as db:
            put(db, mid, {}, "desktop", deleted=True)
        self.assertEqual(self.read("messages", tid="a")["total"], 59)
        self.assertEqual(self.read("activity")["days"][0]["count"], 59)
        self.assertEqual(self.read("search", q="内容 19", mode="exact"), [])

    def test_literal_special_characters_and_scrubbed_secrets(self):
        self.add("a", "公式", [(0, "user", '示例 "A_%" 与 ΔABC\n请复核 password=demo123')])
        for term in ('"a_%"', "δabc", "ΔABC\n请"):
            (hit,) = self.read("search", q=term, mode="exact")
            self.assertNotIn("demo123", hit["text"])
        self.assertEqual(self.read("search", q="demo123", mode="exact"), [])
        self.assertEqual(self.read("search", q="A_%x", mode="exact"), [])
        self.assertEqual(self.client.get("/api/search?q=a&role=tool").status_code, 422)
        self.assertEqual(self.client.get("/api/search?q=a&mode=oops").status_code, 422)

    def test_sparse_overlap_is_not_enough_for_a_related_topic(self):
        index = self.worker.search
        index.index(
            [
                {"id": "a", "text": "检查实验误差"},
                {"id": "b", "text": "升级花卉图像的采集设备"},
            ],
            embed=False,
        )
        self.assertEqual(index.search("花卉图像实验"), ["b"])

    def test_keyword_search_does_not_wait_for_encoder(self):
        index = SearchIndex(self.root / "scratch.db", self.root)
        index.index([{"id": "x", "text": "关键词"}], embed=False)
        started, resume = Event(), Event()

        def cold():
            started.set()
            resume.wait(3)

        with patch.object(index, "_model", side_effect=cold) as model:
            index.warmup()
            try:
                self.assertTrue(started.wait(3))
                self.assertFalse(index.status()["ready"])
                self.assertEqual(index.search("关键词"), ["x"])
                model.assert_called_once()
            finally:
                resume.set()
