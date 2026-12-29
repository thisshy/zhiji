"""Directory readers are exercised with isolated data and no SSH connection."""

import io
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend import project_sources as ps


def remote(path="/projects/group/示例 论文", host="lab-box", kind="ssh"):
    return ps.Source(path=path, host=host, kind=kind)


class ProjectSources(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.base / "实验 01"
        self.folder.mkdir()
        self.source = ps.Source(path=str(self.folder))

    def doc(self, name, text="最近的进展"):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_small_research_snippets_only(self):
        self.doc("README.md", "观察到新的结果。Bearer " + "x" * 23)
        self.doc("论文/正文/最新稿.tex", "中文片段")
        self.doc("实验报告.txt", "A" * 5000 + "最新记录")
        for name in (
            "docs/private/summary.md", ".hidden/README", "config/report.md", ".env", ".keys.tex",
            "credentials.tex", "api_key_notes.md", "报告.py", "参数.csv", "账号记录.txt",
            "论文/正文/子文件夹/实验报告.md", "node_modules/progress.md", "build/main.tex",
        ):
            self.doc(name, "不要读")
        self.doc("experiment.md", "password = unacceptable")
        self.doc("status.txt", "binary\x00")
        self.doc("abstract.txt", "x" * (ps._BYTES + 1))
        before = set(self.folder.rglob("*"))
        rows = ps.scan(self.source)
        self.assertEqual(before, set(self.folder.rglob("*")))
        docs = {d["name"]: d["text"] for d in rows}
        self.assertEqual(set(docs), {"论文/正文/最新稿.tex", "README.md", "实验报告.txt"})
        self.assertIn("已隐藏", docs["README.md"])
        self.assertTrue(docs["实验报告.txt"].endswith("最新记录"))
        self.assertTrue(all(len(row["text"]) <= ps._CHARS and row["ts"] > 0 for row in rows))

    def test_recent_first_and_bounded(self):
        for i in range(25):
            path = self.doc(f"实验-{i}.md", f"第{i}次测量")
            os.utime(path, (1700000000 + i, 1700000000 + i))
        rows = ps.scan(self.source)
        self.assertEqual(len(rows), ps._FILES)
        self.assertEqual(rows[0]["text"], "第24次测量")
        self.assertNotIn("第1次测量", [row["text"] for row in rows])

    def test_linked_files_and_reparse_points(self):
        outside = self.base / "其他文件.txt"
        outside.write_text("原始资料", encoding="utf-8")
        os.link(outside, self.folder / "progress.txt")
        self.assertEqual(ps.scan(self.source), [])
        for attr in (stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_REPARSE_POINT, stat.FILE_ATTRIBUTE_OFFLINE):
            self.assertTrue(ps._unsafe(SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=attr)))

    def test_symlinked_directory(self):
        outside = self.base / "unrelated"
        outside.mkdir()
        (outside / "report.md").write_text("unrelated")
        link = self.folder / "results"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable in this environment")
        self.assertEqual(ps.scan(self.source), [])
        with self.assertRaises(ValueError):
            ps.scan(ps.Source(path=str(link)))

    def test_bad_local_paths_and_stop(self):
        for path in ("./", self.folder.anchor, str(self.folder / ".."), str(self.folder / "missing")):
            with self.subTest(path=path), self.assertRaises(ValueError):
                ps.validate_source(ps.Source(path=path))
        stop = threading.Event()
        stop.set()
        with patch.object(ps.subprocess, "Popen") as popen:
            with self.assertRaisesRegex(ValueError, "停止"):
                ps.scan(remote(), stop=stop, allowed_roots=["/projects/group"])
            popen.assert_not_called()

    def test_allowlist_and_host_validation(self):
        with patch.object(ps.subprocess, "Popen") as popen:
            for source in (
                remote("/projects/groupOther/test"), remote("/projects/group/../other"),
                remote("/projects/group/.ssh"), remote("/"), remote("relative/path"),
                remote(host="user@host"), remote(host="host -ofoo"), remote(host="-option"),
                remote(kind="wsl").model_copy(update={"distro": "abc --exec"}),
            ):
                with self.subTest(source=source), self.assertRaises(ValueError):
                    ps.scan(source, allowed_roots=["/projects/group"])
            for roots in ([], ["/"], None, "/projects/group"):
                with self.assertRaises(ValueError):
                    ps.scan(remote(), allowed_roots=roots)
            popen.assert_not_called()

    def test_only_the_approved_host_is_an_argument(self):
        for kind in ("ssh", "wsl"):
            source = remote(path="/projects/group/课题 'one';$x", kind=kind)
            command = ps._command(ps.validate_source(source, allowed_roots=["/projects/group"]))
            self.assertIn("-oBatchMode=yes", command)
            self.assertIn("-oStrictHostKeyChecking=yes", command)
            self.assertIn("-oClearAllForwardings=yes", command)
            self.assertIn("lab-box", command)
            self.assertNotIn("课题", " ".join(command))
            self.assertNotIn(source.path.encode(), ps._request(source))
            if kind == "wsl":
                self.assertIn("--exec", command)

    def test_malformed_or_untrusted_output(self):
        rows = [
            dict(name="../report.md", text="不应返回", ts=10),
            dict(name="docs/config.tex", text="不应返回", ts=10),
            dict(name="README", text="Bearer " + "x" * 10, ts=10),
            dict(name="review.py", text="不应返回", ts=10),
            dict(name="report.md", text="口令不应出现\npassword=12345", ts=10),
        ]
        with patch.object(ps, "_remote", return_value=rows):
            self.assertEqual(ps.scan(remote(), allowed_roots=["/projects/group"]),
                             [dict(name="README", text="〔已隐藏〕", ts=10)])
        for data in (b"banner", b"x" * (128 * 1024 + 1), json.dumps(rows * 5).encode()):
            proc = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(data), returncode=0)
            proc.poll.return_value = 0
            with patch.object(ps.subprocess, "Popen", return_value=proc), self.assertRaises(ValueError):
                ps.scan(remote(), allowed_roots=["/projects/group"])

    def test_cancel_reaps_reader(self):
        stop = threading.Event()
        proc = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b"[]"))
        proc.poll.side_effect = lambda: stop.set() or None
        with patch.object(ps.subprocess, "Popen", return_value=proc), self.assertRaisesRegex(ValueError, "停止"):
            ps.scan(remote(), stop=stop, allowed_roots=["/projects/group"])
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()

    @unittest.skipUnless(os.name == "posix", "Remote interpreter requires POSIX")
    def test_remote_reader_without_network(self):
        self.doc("实验报告.md")
        self.doc(".hidden/README.md")
        self.doc("config.tex")
        (self.folder / "linked").symlink_to(self.base, target_is_directory=True)
        (self.folder / "report.md").symlink_to(self.folder / "实验报告.md")
        run = [sys.executable, "-I", "-S", "-B", "-X", "utf8", "-"]
        with patch.object(ps, "_command", return_value=run):
            self.assertEqual(ps.scan(remote(str(self.folder)), allowed_roots=[str(self.base)]), ps.scan(self.source))
            with self.assertRaises(ValueError):
                ps.scan(remote(str(self.folder / "linked")), allowed_roots=[str(self.base)])


if __name__ == "__main__":
    unittest.main()
