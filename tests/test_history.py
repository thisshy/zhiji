"""Synthetic Codex stores only. No access to the actual Codex home."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend import history


def user(text):
    return {"type": "userMessage", "content": [{"type": "text", "text": text}]}


def agent(text, phase="final_answer"):
    return {"type": "agentMessage", "text": text, "phase": phase}


def rollout(item, event="response_item"):
    return (
        json.dumps(
            {"timestamp": "2026-01-01T00:00:00.000Z", "type": event, "payload": item},
            ensure_ascii=False,
        )
        + "\n"
    )


def response(role, text, **kwargs):
    return rollout(
        {
            "type": "message",
            "role": role,
            "content": [{"type": "input_text" if role == "user" else "output_text", "text": text}],
            **kwargs,
        }
    )


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "模拟 Codex #1"
        self.home.mkdir()

    def create_databases(self):
        self.state = self.home / "state_5.sqlite"
        self.items = self.home / "thread_history_1.sqlite"
        with closing(sqlite3.connect(self.state)) as db:
            db.executescript("""
                CREATE TABLE threads(id TEXT PRIMARY KEY, source TEXT, thread_source TEXT,
                     name TEXT, title TEXT, created_at INTEGER, updated_at INTEGER, archived INTEGER);
                CREATE TABLE thread_spawn_edges(child_thread_id TEXT);
            """)
        with closing(sqlite3.connect(self.items)) as db:
            db.executescript("""
                CREATE TABLE thread_items(thread_id TEXT, item_type TEXT, rollout_ordinal INTEGER,
                     created_at_ms INTEGER, item_json TEXT);
                CREATE TABLE thread_history_projection_state(thread_id TEXT PRIMARY KEY,
                     items_revision TEXT, next_rollout_byte_offset INTEGER);
                CREATE TABLE thread_realtime_items(thread_id TEXT, item_type TEXT,
                     rollout_ordinal INTEGER, created_at_ms INTEGER, item_json TEXT);
            """)

    def add_thread(self, key, items, source="vscode", archived=0, offset=0):
        with closing(sqlite3.connect(self.state)) as db, db:
            db.execute(
                "INSERT INTO threads VALUES(?,?,NULL,?,?,?,?,?)",
                (key, source, "对话", "自动标题", 1767225600, 1767225601, archived),
            )
        with closing(sqlite3.connect(self.items)) as db, db:
            db.execute(
                "INSERT INTO thread_history_projection_state VALUES(?,?,?)", (key, "v1", offset)
            )
            for index, item in enumerate(items):
                db.execute(
                    "INSERT INTO thread_items VALUES (?,?,?,?,?)",
                    (key, item["type"], index, 1767225600000 + index * 1000, json.dumps(item)),
                )

    def write_log(self, key, entries, archived=False, source="vscode"):
        folder = self.home / ("archived_sessions" if archived else "sessions/2026/01/01")
        folder.mkdir(exist_ok=True, parents=True)
        path = folder / f"rollout-{key}.jsonl"
        path.write_bytes((rollout({"id": key, "source": source}, "session_meta") + entries).encode())
        return path

    def test_visible_messages_only_and_no_writes(self):
        self.create_databases()
        self.add_thread(
            "root",
            [
                user("# AGENTS.md instructions\n<INSTRUCTIONS>隐藏</INSTRUCTIONS>"),
                user("<environment_context>隐藏</environment_context>原始问题"),
                agent("进度", "commentary"),
                {"type": "reasoning", "text": "思考"},
                {"type": "commandExecution", "text": "工具输出"},
                {"type": "subAgentActivity", "text": "子代理"},
                agent(
                    "最终答复\n::git-commit{path=/hidden}\n<oai-mem-citation>来源</oai-mem-citation>"
                ),
                user("<heartbeat>隐藏</heartbeat>"),
                agent("自动化的答复"),
                user("重复问题"),
                agent("旧版本答复", None),
                user("重复问题"),
                agent("等待", "commentary"),
            ],
            archived=1,
        )
        before = {p.name: p.read_bytes() for p in self.home.iterdir()}
        with patch.object(history.sqlite3, "connect", wraps=sqlite3.connect) as connect:
            (thread,) = history.iter_threads(self.home)
            self.assertTrue(
                all("mode=ro" in c.args[0] and c.kwargs["uri"] for c in connect.call_args_list)
            )
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.home.iterdir()})
        self.assertTrue(thread["archived"])
        self.assertEqual(thread["title"], "对话")
        self.assertEqual(thread["updated"], 1767225611)
        messages = thread["messages"]
        self.assertEqual(
            [m["text"] for m in messages],
            ["原始问题", "最终答复", "重复问题", "旧版本答复", "重复问题"],
        )
        self.assertEqual(len({m["id"] for m in messages}), len(messages))

    def test_mask_wrappers_preserve_annotations_and_answers(self):
        self.create_databases()
        self.add_thread(
            "answers",
            [
                user(
                    "# Files mentioned by the user:\n## /hidden/report.pdf\n## My request:\n分析结果"
                ),
                user(
                    "# Context from my IDE setup:\n## Open tabs:\n/secret\n## My request for Codex:\n继续"
                ),
                user(
                    "# Response annotations:\n<response-annotations>\n"
                    '[{"text":"旧答复","annotation":"有误","source":{"path":"隐藏"}}]\n'
                    "</response-annotations>\n## My request:\n重新核对"
                ),
                user(
                    '# Selected text:\n## Selection 1:\n{"path":"隐藏","annotation":"保留"}\n## My request:'
                ),
                user("# Diff comments:\n## 1\nFile: /secret\nComment:\n加上标题\n\n## My request:"),
                user(
                    '<send_user_message_question_reply>[{"question":"隐藏","answer":"方案二"}]'
                    "</send_user_message_question_reply>"
                ),
                {"type": "userMessage", "content": [{"type": "localImage", "path": "/private"}]},
                agent("图中有两条曲线"),
            ],
        )
        (result,) = history.iter_threads(self.home)
        self.assertEqual(
            [m["text"] for m in result["messages"]],
            ["分析结果", "继续", "有误\n重新核对", "保留", "加上标题", "方案二", "图中有两条曲线"],
        )

    def test_subagents_and_own_analysis_are_excluded(self):
        self.create_databases()
        self.add_thread("worker", [user("隐藏")], source='{"subagent":{"thread_spawn":{}}}')
        self.add_thread("edge", [user("隐藏")])
        with closing(sqlite3.connect(self.state)) as db, db:
            db.execute("INSERT INTO thread_spawn_edges VALUES('edge')")
        self.add_thread(
            "internal", [user("更早的对话"), user("[ZHIJI_INTERNAL] 分析"), agent("隐藏")]
        )
        self.add_thread("live", [user("用户原文")])
        self.write_log("hidden", response("user", "隐藏"), source={"subagent": "review"})
        self.write_log("self", response("user", "[ZHIJI_INTERNAL] 隐藏"))
        self.assertEqual([t["id"] for t in history.iter_threads(self.home)], ["live"])

    def test_incremental_and_live_wal(self):
        self.create_databases()
        for key in ("a", "b"):
            self.add_thread(key, [user(key)])
        first = list(history.iter_threads(self.home))
        known = {t["id"]: t["fingerprint"] for t in first}
        with patch.object(history, "_items", wraps=history._items) as read:
            self.assertEqual(list(history.iter_threads(self.home, known)), [])
            read.assert_not_called()
            with closing(sqlite3.connect(self.items)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute(
                    "UPDATE thread_history_projection_state SET items_revision='v2' WHERE thread_id='a'"
                )
                db.execute(
                    "INSERT INTO thread_items VALUES('a','agentMessage',1,1767225601000,?)",
                    (json.dumps(agent("刚写入")),),
                )
                db.commit()
                (changed,) = history.iter_threads(self.home, known)
            self.assertEqual(changed["id"], "a")
            self.assertEqual(changed["messages"][-1]["text"], "刚写入")
            self.assertEqual(changed["messages"][0]["id"], first[0]["messages"][0]["id"])
            self.assertEqual(read.call_count, 1)
        with closing(sqlite3.connect(self.state)) as db, db:
            db.execute("UPDATE threads SET archived=1, name='新标题' WHERE id='b'")
        known["a"] = changed["fingerprint"]
        (renamed,) = history.iter_threads(self.home, known)
        self.assertEqual((renamed["title"], renamed["archived"]), ("新标题", True))

    def test_legacy_and_projected_tail_share_stable_ids(self):
        key = "abc"
        path = self.write_log(
            key,
            (
                response("developer", "内部")
                + response("user", "问题")
                + rollout({"type": "user_message", "message": "问题"}, "event_msg")
                + response("assistant", "处理中", phase="commentary")
                + response("assistant", "答复")
                + rollout({"type": "task_complete", "last_agent_message": "答复"}, "event_msg")
            ),
            archived=True,
        )
        (legacy,) = history.iter_threads(self.home)
        self.assertTrue(legacy["archived"])
        self.assertEqual([m["text"] for m in legacy["messages"]], ["问题", "答复"])
        self.create_databases()
        self.add_thread(key, [user("问题"), agent("答复")], archived=1, offset=path.stat().st_size)
        with path.open("ab") as f:
            f.write(response("user", "补充").encode() + b'{"payload":')
        (changed,) = history.iter_threads(self.home)
        self.assertEqual(
            [m["id"] for m in changed["messages"][:2]], [m["id"] for m in legacy["messages"]]
        )
        self.assertEqual(changed["messages"][-1]["text"], "补充")

    def test_voice_and_fallback_schema(self):
        self.create_databases()
        self.add_thread("voice", [user("<realtime_delegation>隐藏</realtime_delegation>")])
        with closing(sqlite3.connect(self.items)) as db, db:
            db.execute("DROP TABLE thread_history_projection_state")
            for n, role in enumerate(("user", "assistant")):
                db.execute(
                    "INSERT INTO thread_realtime_items VALUES('voice','transcript_segment',?,?,?)",
                    (n, 1767225600000 + n * 1000, json.dumps({"role": role, "text": role})),
                )
        (thread,) = history.iter_threads(self.home)
        self.assertEqual([m["role"] for m in thread["messages"]], ["user", "assistant"])

    def test_completed_items_context_and_rollback(self):
        hidden = {
            "type": "message",
            "role": "user",
            "content": [{"type": "input_text", "text": "私有上下文"}],
            "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["unknown"]},
        }

        def completed(kind, text, **kwargs):
            return rollout(
                {
                    "type": "item_completed",
                    "item": {
                        "type": kind,
                        "content": [{"type": "Text", "text": text}],
                        **kwargs,
                    },
                },
                "event_msg",
            )

        self.write_log(
            "completed",
            (
                rollout(hidden)
                + response("user", "问题")
                + completed("UserMessage", "问题")
                + completed("AgentMessage", "进度", phase="commentary")
                + completed("AgentMessage", "仅有完成事件的答案", phase="final_answer")
                + response("user", "已回滚")
                + response("assistant", "已回滚")
                + rollout({"type": "thread_rolled_back", "num_turns": 1}, "event_msg")
            ),
        )
        (result,) = history.iter_threads(self.home)
        self.assertEqual([m["text"] for m in result["messages"]], ["问题", "仅有完成事件的答案"])
