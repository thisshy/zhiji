"""Synthetic data only. No access to the user profile or chat store."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from backend import retrieval
from backend.retrieval import MODEL, SearchIndex

MODELS = Path(__file__).resolve().parents[2] / "app" / "models"
DOCS = [
    {"id": "sleep", "text": "这几天失眠，躺在床上直到凌晨都很清醒。"},
    {"id": "travel", "text": "我乘高铁去海边度假，还特意订了临海酒店。"},
    {"id": "pet", "text": "小猫的疫苗已经打过了，明天带它去宠物医院复查。"},
    {"id": "map", "text": "设计师正在绘制植物园的导览图，准备标注步行路线。"},
]


class SearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "中文测试" / "search.db"
        self.index = SearchIndex(self.path, self.root)

    def test_incremental_and_prune(self):
        index = self.index
        self.assertFalse(index.status()["ready"])
        self.assertEqual(index.index(DOCS), 4)
        self.assertEqual(index.index(DOCS), 0)
        self.assertEqual(index.search("疫苗"), ["pet"])
        self.assertEqual(index.search("   "), [])
        self.assertEqual(index.search("疫苗", 0), [])
        self.assertEqual(index.search("' OR 1=1; --"), [])
        self.assertEqual(index.index([{"id": "pet", "text": "  新计划 X-ABC " * 2000}]), 1)
        self.assertEqual(index.search("疫苗"), [])
        self.assertEqual(index.search("x-abc"), ["pet"])
        self.assertEqual(index.prune({"pet"}), 3)
        self.assertEqual(SearchIndex(self.path, self.root).status()["count"], 1)
        self.assertEqual(index.index([{"id": "pet", "text": " "}]), 1)
        self.assertEqual(index.status()["count"], 0)

    def test_damaged_files(self):
        directory = self.root / MODEL
        directory.mkdir()
        for name in retrieval.MODEL_FILES:
            (directory / name).write_bytes(b"bad")
        self.assertFalse(self.index.status()["ready"])
        self.index.index(DOCS)
        self.assertEqual(self.index.search("高铁"), ["travel"])

    def test_missing_extension(self):
        with (
            patch.object(retrieval, "verified", return_value=True),
            patch.object(retrieval, "_enable_vec", side_effect=ImportError),
        ):
            self.assertFalse(self.index.status()["ready"])
            self.index.index(DOCS)
            self.assertEqual(self.index.search("高铁"), ["travel"])

    def test_query_and_prune_while_encoding(self):
        started = Event()
        resume = Event()

        class SlowEncoder:
            def encode(self, texts):
                if len(texts) > 1:
                    started.set()
                    resume.wait(5)
                return [bytes(2048)] * len(texts)

        index = self.index
        with patch.object(index, "_model", return_value=SlowEncoder()), ThreadPoolExecutor(1) as pool:
            task = pool.submit(index.index, DOCS)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(index.search("疫苗")[0], "pet")
                self.assertEqual(index.prune({"travel"}), 3)
            finally:
                resume.set()
            task.result(timeout=5)
        self.assertEqual(index.status()["vectors"], 1)
        self.assertEqual(index.status()["count"], 1)
        self.assertEqual(index.search("疫苗"), [])

    @unittest.skipUnless((MODELS / MODEL).is_dir(), "未安装离线模型")
    def test_real_model_backfill_and_paraphrase(self):
        self.index.index(DOCS)
        index = SearchIndex(self.path, MODELS)
        self.assertTrue(index.status()["ready"])
        self.assertEqual(index.index(DOCS), 4)
        self.assertEqual(index.status()["vectors"], 4)
        self.assertEqual(index.index(DOCS), 0)
        self.assertEqual(index.search("晚上睡不着", 1), ["sleep"])
        self.assertEqual(index.search("植物园地图", 1), ["map"])
        self.assertEqual(index.prune({"map"}), 3)
        self.assertEqual(index.status()["vectors"], 1)
        self.index.index([{"id": "map", "text": "周日爬山"}])
        self.assertEqual(index.status()["vectors"], 0)
        self.assertEqual(index.index([{"id": "map", "text": "周日爬山"}]), 1)


if __name__ == "__main__":
    unittest.main()
