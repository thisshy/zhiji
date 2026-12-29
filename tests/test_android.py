"""Private Android packages must bind only to the intended computers."""

import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from scripts.build_android import endpoints, host_address


class AndroidEndpoints(unittest.TestCase):
    def options(self, **options):
        return Namespace(**(dict(desktop=None, laptop=None, config=None, emulator=False) | options))

    def test_accept_only_tailnet_ipv4_and_fixed_port(self):
        target = "http://100.64.0.9:18418"
        for value in ("100.64.0.9", "100.64.0.9:18418", target + "/"):
            self.assertEqual(host_address(value), target)
        for value in (
            "127.0.0.1", "100.128.0.1", "100.63.255.255", "example.org",
            "https://100.64.0.9", "100.64.0.9:18417", "user@100.64.0.9",
            "100.64.0.9/path", "100.64.0.9?secret=1", "100.64.0.9#extra",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                host_address(value)

    def test_bind_from_either_installation(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            expected = ("http://100.64.0.9:18418", "http://100.64.0.8:18418")
            for index, role in enumerate(("desktop", "laptop")):
                config.write_text(json.dumps({
                    "device": role, "mobile_host": ["100.64.0.9", "100.64.0.8"][index],
                    "mobile_peer": "100.64.0.7", "peer_url": expected[1 - index],
                }), encoding="utf-8-sig")
                self.assertEqual(endpoints(self.options(config=config)), expected)

    def test_require_distinct_targets(self):
        self.assertEqual(endpoints(self.options(laptop="100.64.0.9")), ("", "http://100.64.0.9:18418"))
        for args in (self.options(), self.options(desktop="100.64.0.9", laptop="100.64.0.9:18418")):
            with self.assertRaises(ValueError):
                endpoints(args)

    def test_isolate_emulator(self):
        self.assertEqual(endpoints(self.options(emulator=True)),
                         ("http://127.0.0.1:18418", "http://127.0.0.1:18419"))
        with self.assertRaises(ValueError):
            endpoints(self.options(emulator=True, laptop="100.64.0.9"))
