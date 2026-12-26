"""Cross-day behavior on a disposable store. All material is fictional."""

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import continuity, dialogue, history, snapshot, thinking
from backend.common import connect, get, put, records, set_local, setup, stamp
from backend.library import publish, unpublish
from backend.options import AnalysisOptions
from backend.server import create_app
from backend.tasks import Worker


class Longitudinal(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        setup(self.root, "laptop")
        self.worker = Worker(self.root)
        self.worker.history.home = self.root / "no-codex"
        self.client = self.enterContext(
            TestClient(
                create_app(self.worker),
                base_url="http://127.0.0.1:18417",
                headers={"X-Zhiji": "1"},
                client=("127.0.0.1", 1234),
            )
        )
        self.now = stamp()
        self.today = date.today().isoformat()
        self.rows = [
            (90, "我打算把社区地图上的每条巷子都画清楚。"),
            (56, "我担心社区地图上名字太多看不清楚。"),
            (2, "后来决定请邻居试着用社区地图找路。"),
            (0, "实测三位邻居中有两位在桥头迷了路，我把社区地图上的桥画大了。"),
        ]
        with connect(self.root) as db:
            publish(
                db,
                dict(
                    id="map",
                    title="社区地图",
                    archived=False,
                    created=self.now - 90 * 86400,
                    updated=self.now,
                    messages=[
                        dict(role="user", id=str(i), text=t, ts=self.now - d * 86400)
                        for i, (d, t) in enumerate(self.rows)
                    ],
                ),
                "laptop",
            )

    def sample(self, root, prompt, schema):
        self.assertIn("journeys", schema["required"])
        parts = json.loads(prompt.splitlines()[-1])
        ids = [n for n, *rest in sorted(parts, key=lambda row: row[1])]
        return dict(
            insights=[],
            memories=[],
            question=dict(prompt="", hint="", sources=[]),
            journeys=[
                dict(
                    topic="一份地图的读者",
                    continuation=0,
                    opinion=1,
                    revision="我当初只考虑了信息量，漏掉了人在桥头怎么找路。",
                    steps=[
                        dict(source=number, text=text, stage=label)
                        for number, (_, text), label in zip(
                            ids, self.rows, ["起点", "犹豫", "转折", "结果"]
                        )
                    ],
                )
            ],
            letter=dict(
                title="桥头那几步",
                paragraphs=[
                    "你当初想把每条巷子都画进去。几个月前，地图上的空白大概很碍眼。",
                    "后来你亲自看着邻居找路。两个人在桥头停下，你回去把桥画大了。现在你留出了位置给那几步迟疑。",
                ],
                sources=ids[:4],
            ),
        )

    def test_journey_letter_reconsideration_and_removal(self):
        with connect(self.root) as db:
            msg = next(records(db, "message"))[1]
            ref = dict(mid=msg["id"], tid="map", title="社区地图", ts=msg["ts"])
            put(
                db,
                "insight:past",
                dict(
                    id="insight:past",
                    date=thinking.day(msg["ts"]),
                    ts=msg["ts"],
                    title="画巷子",
                    lead="多画点巷子。",
                    action="",
                    refs=[ref],
                ),
                "laptop",
            )
        thinking.daily(self.root, "laptop", generate=self.sample)
        story = self.client.get("/api/journeys").json()[0]
        self.assertEqual(story["earlier"], "多画点巷子。")
        self.assertEqual([s["stage"] for s in story["steps"]], ["起点", "犹豫", "转折", "结果"])
        (letter,) = self.client.get("/api/state").json()["letters"]
        self.assertFalse(letter["read"])
        self.assertEqual(
            self.client.post(
                "/api/letter/read", json=dict(id=letter["id"], enabled=True)
            ).status_code,
            200,
        )
        thinking.daily(self.root, "laptop", generate=self.sample)
        with connect(self.root) as db:
            (letter,) = snapshot.collections(db)["letters"]
            self.assertTrue(letter["read"])
            self.assertEqual(len(continuity.journeys(db, True)), 1)
            unpublish(db, "map", "laptop")
            self.assertFalse(snapshot.collections(db)["letters"])
            self.assertFalse(list(records(db, "feedback")))

    def test_invalid_or_early_letters_not_saved(self):
        def short(*args):
            value = self.sample(*args)
            value["letter"]["sources"] = value["letter"]["sources"][1:]
            value["journeys"][0]["steps"][1]["source"] = 999
            return value

        thinking.daily(self.root, "laptop", generate=short)
        with connect(self.root) as db:
            self.assertFalse(list(records(db, "feedback")))
            self.assertTrue(continuity.journeys(db, True)[0]["local"])
            self.assertEqual(continuity.journeys(db, False), [])
            set_local(db, "analysis_options", {"letters": False})
        thinking.daily(self.root, "laptop", generate=self.sample)
        self.assertFalse(snapshot.state(self.worker)["letters"])

    def test_no_automatic_letter_on_unchanged_evidence(self):
        thinking.daily(self.root, "laptop", generate=self.sample)
        with connect(self.root) as db:
            mapping = {
                i: dict(ts=self.now - d * 86400, mid=str(i)) for i, d in enumerate((120, 61, 0))
            }
            self.assertFalse(continuity.catalogue(db, self.today, mapping, AnalysisOptions())[1])

    def test_short_decision_and_quoted_answer_are_separate(self):
        body = '# Response annotations:\n<response-annotations>\n[{"text":"把地图改成折页","annotation":"这个可以"}]\n</response-annotations>\n## My request:'
        msg = history._content(body, "user")
        pick = history._clean_user(
            '<send_user_message_question_reply>[{"question":"改成哪种纸张？","answer":"第二种"}]</send_user_message_question_reply>'
        )
        test = history._visible(
            "new",
            [
                ("user", v, self.now + i - 10)
                for i, v in enumerate(["我决定每天都自动同步文件。", "改成手动", msg, pick])
            ],
            [],
            self.now,
        )
        with connect(self.root) as db:
            publish(
                db,
                dict(
                    id="new",
                    title="示例",
                    archived=False,
                    created=self.now,
                    updated=self.now,
                    messages=test,
                ),
                "laptop",
            )
            parts, mapping = thinking.choose(db, self.today)
            self.assertIn("改成手动", [row[-1] for row in parts])
            quoted = next(row for row in parts if row[-1] == "这个可以")
            self.assertIn("把地图改成折页", quoted[2])
            self.assertIn("改成哪种纸张", str(parts))
            thinking.verify_samples(db, parts, mapping, 215)
            self.assertNotIn("把地图改成折页", str(thinking.choose(db, self.today, outcomes=False)))

    def test_no_repeated_question_and_orphaned_answer(self):
        def ask(*args):
            v = self.sample(*args)
            v["question"] = dict(prompt="你希望谁来试用地图？", hint="", sources=[1])
            return v

        thinking.daily(self.root, "laptop", generate=ask)
        q = snapshot.state(self.worker)["questions"][0]
        self.client.post("/api/answer", json=dict(question=q["id"], text="请邻居看。"))
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        counts = thinking.daily(self.root, "laptop", tomorrow, generate=ask)
        self.assertEqual(counts["question"], 0)
        with connect(self.root) as db:
            unpublish(db, "map", "laptop")
            self.assertIsNone(get(db, "answer:" + q["id"]))

    def test_reminder_and_memory_lifecycle(self):
        with connect(self.root) as db:
            mid, msg = next(records(db, "message"))
            ref = dict(mid=mid, tid="map", title="社区地图", ts=msg["ts"])
            for key in ("insight:map", "memory:old", "memory:new"):
                put(
                    db,
                    key,
                    dict(
                        id=key,
                        ts=self.now,
                        date=self.today,
                        refs=[ref],
                        title=key,
                        action="",
                        lead=key,
                    ),
                    "laptop",
                )

        def post(**fields):
            return self.client.post("/api/feedback", json=fields)

        self.assertTrue(post(id="insight:map", status="later").is_success)
        with connect(self.root) as db:
            self.assertTrue(thinking.suppressed(db, dict(title="提醒"), [ref]))
            with patch("backend.thinking.stamp", return_value=self.now + 9 * 86400):
                self.assertFalse(thinking.suppressed(db, dict(title="提醒"), [ref]))
        post(id="memory:old", vote="agree")
        post(id="memory:new", vote="agree", note="我重视清晰。")
        post(id="memory:new", vote="agree", note="我重视易读。", replaces="memory:old")
        self.assertEqual(
            post(id="memory:old", vote="agree", replaces="memory:new").status_code, 409
        )
        with connect(self.root) as db:
            mem = {m["id"]: m for m in snapshot.collections(db)["memories"]}
            self.assertEqual(mem["memory:old"]["replacedBy"], "memory:new")
            self.assertEqual(len(mem["memory:new"]["feedback"]["changes"]), 2)
            self.assertEqual(dialogue.related(db, [ref]), ["我重视易读。"])
            self.assertNotIn(
                "memory:old", (self.root / "memory" / "已确认记忆.md").read_text(encoding="utf-8")
            )

    def test_rules_and_group_suggestions_do_not_reassign(self):
        rules = self.client.get("/api/rules").json()
        rules.update(owner_names=["地图"], exclude_names=["花店"])
        with connect(self.root) as db:
            db.execute(
                "INSERT INTO local_threads VALUES(?,?,?,?,?,?,?)",
                ("unconfirmed", "a", "地图花店", "unknown", "", 1, 0),
            )
        self.assertTrue(self.client.post("/api/rules", json=rules).is_success)
        data = self.client.get("/api/suggestions").json()
        self.assertEqual(data[0]["owner"], "other")
        self.assertEqual(self.client.get("/api/state").json()["stats"]["unknown"], 1)
        self.assertEqual(
            self.client.post("/api/rules", json=dict(rules, owner_patterns=["("])).status_code, 400
        )
        self.assertEqual(self.client.get("/api/rules").json(), rules)
