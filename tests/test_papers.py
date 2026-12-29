"""Offline feed and model fixtures. No network, account or real paper data required."""

import json
import threading
import unittest
from collections import Counter
from unittest.mock import patch

from backend import papers


RSS = b"""<rss xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:a="http://arxiv.org/schemas/atom">
<channel><pubDate>Fri, 05 Jun 2026 00:00:00 -0500</pubDate>
<item><title>Gravitational waves from nearby stars</title><link>https://arxiv.org/abs/2606.00001v2</link>
<a:announce_type>new</a:announce_type><dc:creator>A. Author, B. Author</dc:creator>
<description>arXiv:2606.00001v2 Announce Type: new
Abstract: A synthetic signal.</description></item>
<item><title>Old gravitational waves</title><link>https://arxiv.org/abs/2601.00001</link>
<a:announce_type>replace-cross</a:announce_type></item>
<item><title>Another topic</title><link>https://arxiv.org/abs/2606.00019</link>
<description>Irrelevant material.</description></item>
<item><title>Unsupported link</title><link>https://example.org</link></item>
</channel></rss>"""

ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:ax="http://arxiv.org/schemas/atom">
<entry><id>http://arxiv.org/abs/2606.00001v2</id><title>Title</title><summary>A synthetic signal.</summary>
<published>2026-06-04T01:00:00Z</published><author><name>A. Author</name></author>
<ax:doi>10.1000/ABC</ax:doi></entry></feed>"""

INSPIRE = {"metadata": {
    "control_number": 98765, "authors": [{"full_name": "A. Author"}], "preprint_date": "2026-06-03",
    "titles": [{"title": "Gravitational waves from nearby stars"}], "abstracts": [{"value": "A signal."}],
    "dois": [{"value": "10.1000/ABC", "material": "publication"}, {"value": "10.1000/dataset", "material": "data"}],
    "arxiv_eprints": [{"value": "2606.00001"}],
}}


def sample(n, title, day="2026-06-04"):
    return papers._paper([f"2606.{n:05d}"], title, "Abstract", "", day, "arXiv")


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()
        self.args = dict(
            projects=[dict(id="proj", title="引力波探测", body="unpublished_plans", keywords="星系")],
            topics="private_keyword 引力波", count=4, today="2026-06-07", history=[],
            existing=set(), generate=None, stop=self.stop,
        )

    def recommend(self, **kwargs):
        return papers.recommend(**(self.args | kwargs))

    def test_normalize_versions_aliases_and_links(self):
        for value in ("arXiv:2606.00001v5", "https://arxiv.org/abs/2606.00001v2#section",
                      "https://arxiv.org/pdf/2606.00001.pdf?download=1",
                      "doi:10.48550/arXiv.2606.00001", "2606.00001"):
            self.assertEqual(papers.canonical_paper(value), "arxiv:2606.00001")
        self.assertEqual(papers.canonical_paper("hep-ph/0101001v3"), "arxiv:hep-ph/0101001")
        self.assertEqual(papers.canonical_paper("https://doi.org/10.1000/AbC"), "doi:10.1000/abc")
        for value in ("98765", "INSPIRE:98765", "https://inspirehep.net/literature/98765"):
            self.assertEqual(papers.canonical_paper(value), "inspire:98765")

    @patch("backend.papers._read")
    def test_only_known_routes(self, read):
        for value in ("", "a paper", "2615.00001", "file:///tmp/foo", "http://127.0.0.1:8080",
                      "https://arxiv.org@example.org/abs/2606.00001", "https://arxiv.org:8080/abs/2606.00001",
                      "https://inspirehep.net/authors/98765", "https://arxiv.org.evil/abs/2606.00001",
                      "doi:10.1000/../../other", "10.1000/abc?x=4", "https://doi.org/10.1000/%2E%2E/api"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                papers.fetch_one(value)
        read.assert_not_called()

    @patch("backend.papers._arxiv", return_value=papers.ET.fromstring(ATOM))
    @patch("backend.papers._read", return_value=json.dumps(INSPIRE).encode())
    def test_manual_lookup_uses_verified_metadata(self, read, atom):
        row = papers.fetch_one("arxiv:2606.00001v1")
        self.assertEqual((row["url"], row["authors"]), ("https://arxiv.org/abs/2606.00001", "A. Author"))
        self.assertEqual(row["published"], "2026-06-04")
        self.assertEqual(row["aliases"], ["doi:10.1000/abc"])
        for value in ("doi:10.1000/abc", "98765"):
            item = papers.fetch_one(value)
            self.assertEqual(item["paperKey"], row["paperKey"])
            self.assertEqual(item["aliases"], ["inspire:98765", "doi:10.1000/abc"])
        atom.side_effect = TimeoutError
        self.assertEqual(papers.fetch_one("2606.00001")["source"], "INSPIRE")
        with self.assertRaisesRegex(ValueError, "未查到"):
            papers.fetch_one("99999")
        read.side_effect = TimeoutError
        with self.assertRaisesRegex(ValueError, "暂时不可用"):
            papers.fetch_one("98765")

    @patch("backend.papers._next_arxiv", 0)
    @patch("backend.papers._read")
    def test_public_requests_and_cross_source_identity(self, read):
        def serve(url):
            if url == papers._RSS:
                return RSS
            if url == papers._LATEST:
                return json.dumps({"hits": {"hits": [{"metadata": None}, INSPIRE]}}).encode()
            self.fail("Unexpected URL")
        read.side_effect = serve
        result = self.recommend()
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual((item["body"], item["project"]), ("A synthetic signal.", "proj"))
        self.assertEqual(item["authors"], "A. Author, B. Author")
        self.assertEqual(item["published"], "2026-06-05")
        self.assertIn("inspire:98765", item["aliases"])
        self.assertNotIn("private_keyword", str(read.call_args_list))
        self.assertNotIn("unpublished", str(read.call_args_list))
        self.assertEqual(read.call_count, 2)

    @patch("backend.papers._next_arxiv", 0)
    @patch("backend.papers.time.monotonic", return_value=90)
    @patch("backend.papers.time.sleep")
    @patch("backend.papers._read")
    def test_arxiv_throttles_both_routes_and_rejects_xml_entities(self, read, sleep, clock):
        read.side_effect = [RSS, b'<!DOCTYPE foo [<!ENTITY example "value">]><foo>&example;</foo>']
        papers._arxiv(papers._RSS)
        with self.assertRaisesRegex(ValueError, "异常"):
            list(papers._atom("2606.00001"))
        self.assertGreaterEqual(sleep.call_args.args[0], 3)

    @patch("backend.papers._recent")
    @patch("backend.papers._rss")
    def test_pause_during_first_request_skips_the_next_source_and_model(self, rss, recent):
        def cancel():
            self.stop.set()
            return [sample(2, "Gravitational waves")]

        rss.side_effect = cancel
        self.assertFalse(self.recommend(generate=self.fail)["items"])
        recent.assert_not_called()

    @patch("backend.papers._rss", return_value=[sample(1, "Gravitational waves")])
    @patch("backend.papers._recent", return_value=[papers._inspire(INSPIRE)])
    def test_skip_existing_archived_deleted_or_manually_added(self, recent, rss):
        for filters in ({"existing": {"arxiv:2606.00001"}}, {"history": [{"paperKey": "inspire:98765"}]},
                        {"skip": lambda key: key == "doi:10.1000/abc"}):
            self.assertFalse(self.recommend(**filters)["items"])
        self.assertFalse(self.recommend(today="2027-08-01")["items"])

    @patch("backend.papers._rss", side_effect=TimeoutError)
    @patch("backend.papers._recent", return_value=[papers._inspire(INSPIRE)])
    def test_partial_offline_empty_and_pause_are_distinct(self, recent, rss):
        result = self.recommend()
        self.assertEqual(len(result["items"]), 1)
        self.assertIn("arXiv", result["notice"])
        recent.return_value = []
        self.assertIn("没有", self.recommend()["notice"])
        recent.side_effect = TimeoutError
        with self.assertRaisesRegex(ValueError, "暂时无法"):
            self.recommend()
        self.stop.set()
        self.assertIn("暂停", self.recommend()["notice"])
        self.assertEqual(rss.call_count, 3)
        self.stop.clear()
        self.assertIn("关键词", self.recommend(projects=[], topics="")["notice"])
        self.assertEqual(rss.call_count, 3)

    @patch("backend.papers._rss", return_value=[sample(1, "Gravitational waves")])
    @patch("backend.papers._recent", return_value=[])
    def test_model_cannot_replace_metadata_and_failure_keeps_abstract(self, recent, rss):
        def model(prompt, schema):
            self.assertIn("Gravitational waves", prompt)
            self.assertIn("items", schema["properties"])
            return {"items": [dict(index=1, body="中文概述", why="跟当前项目有关", method="比较实验",
                                   overlap="仅有摘要", advice="核对原文", url="https://example.org", title="Fake")]}
        item = self.recommend(generate=model)["items"][0]
        self.assertEqual(item["body"], "中文概述")
        self.assertEqual((item["title"], item["url"]), ("Gravitational waves", "https://arxiv.org/abs/2606.00001"))
        self.assertEqual(self.recommend(generate=lambda *_: {"items": []})["items"], [])
        result = self.recommend(generate=lambda *_: {"items": [{"index": 9}]})
        self.assertIn("原始摘要", result["notice"])
        self.assertEqual(result["items"][0]["body"], "Abstract")

        def pause(*_):
            self.stop.set()
            raise RuntimeError()

        self.assertEqual(self.recommend(generate=pause)["items"], [])

    @patch("backend.papers._recent", return_value=[])
    @patch("backend.papers._rss")
    def test_explicit_cross_field_project_can_be_core(self, rss, recent):
        rss.return_value = [sample(2, "Deep learning for gravitational-wave parameter inference")]
        result = self.recommend(
            projects=[dict(id="project", title="基于神经网络的引力波参数估计", body="", keywords="")],
            topics="",
        )
        self.assertEqual(result["items"][0]["bucket"], "核心")
        self.assertEqual(result["items"][0]["project"], "project")

    @patch("backend.papers._rss")
    @patch("backend.papers._recent", return_value=[])
    def test_history_weighted_allocation_and_scarcity(self, recent, rss):
        history = []
        for day in range(10):
            rss.return_value = [
                sample(3*day + 1, f"Gravitational waves in space {day}"),
                sample(3*day + 2, f"Machine learning for gravitational waves {day}"),
                sample(3*day + 3, f"A survey of machine learning {day}"),
            ]
            result = self.recommend(history=history, count=1, topics="引力波、机器学习", projects=[])
            history.extend(result["items"])
        self.assertEqual(Counter(p["bucket"] for p in history), {"核心": 7, "交叉": 2, "探索": 1})
        rss.return_value = [sample(50, "Gravitational waves in space"), sample(51, "Gravitational waves in space")]
        self.assertEqual(len(self.recommend(count=5)["items"]), 1)
