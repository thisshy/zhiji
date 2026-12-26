"""Access for one designated Tailscale node. The link carries no credentials."""

from __future__ import annotations

import ipaddress
import json
import os
import subprocess
import threading
import time
from pathlib import Path

from .common import REMOTE, connect, local, set_local

TAILNET = ipaddress.IPv4Network("100.64.0.0/10")


def address(value):
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return ""
    return str(ip) if ip in TAILNET else ""


def node_id(peer):
    """Ask the local Tailscale daemon, never the HTTP client, for the device identity."""
    exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    try:
        result = subprocess.run(
            [str(exe), "whois", "--json", peer],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
            timeout=4,
        )
        node = json.loads(result.stdout)["Node"]
        stable = node["StableID"]
        if isinstance(stable, str) and stable and peer + "/32" in node["Addresses"]:
            return stable
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
        pass
    return ""


class PhoneAccess:
    def __init__(self, root, cfg):
        self.root = root
        self.host = address(cfg.get("mobile_host"))
        self.peer = address(cfg.get("mobile_peer"))
        valid = self.host and self.peer and self.host != self.peer
        self.url = f"http://{self.host}:{REMOTE}" if valid else ""
        self._lock = threading.Lock()
        self._expires = 0
        with connect(root) as db:
            self._node = local(db, "phone_node", "") if valid else ""

    @property
    def enabled(self):
        return bool(self._node)

    def set_enabled(self, enabled):
        """Only called from the loopback settings screen."""
        with self._lock:
            if enabled and not self.url:
                raise ValueError("请先配置电脑和手机的 Tailscale 地址。")
            identity = node_id(self.peer) if enabled else ""
            if enabled and not identity:
                raise ValueError("无法核对手机身份。请检查两端的 Tailscale 连接。")
            with connect(self.root) as db:
                set_local(db, "phone_node", identity)
            self._node = identity
            self._expires = 0

    def permits(self, peer, *, fresh=False):
        if not self.enabled or peer != self.peer:
            return False
        with self._lock:
            if not self.enabled:
                return False
            # Recheck every navigation. Reuse a successful lookup briefly for its assets and API calls.
            if fresh or time.monotonic() >= self._expires:
                self._expires = 0
                if node_id(peer) != self._node:
                    return False
                self._expires = time.monotonic() + 30
            return True
