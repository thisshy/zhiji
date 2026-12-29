"""Pinned Tailscale identities for the phone and its optional app-only connection."""

from __future__ import annotations

import ipaddress
import json
import os
import re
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


def _tailscale(*args):
    """Read identities from the local daemon, never from request headers."""
    exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    try:
        result = subprocess.run(
            [str(exe), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
            timeout=4,
        )
        return json.loads(result.stdout)
    except (ValueError, OSError, subprocess.SubprocessError):
        return {}


def node_id(peer):
    node = _tailscale("whois", "--json", peer).get("Node") or {}
    stable = node.get("StableID")
    if isinstance(stable, str) and peer + "/32" in (node.get("Addresses") or []):
        return stable
    return ""


def app_nodes(phone, pinned):
    """Offer only the owner's Zhiji clients. A name match is never authorization."""
    status = _tailscale("status", "--json")
    owner = (status.get("Self") or {}).get("UserID")
    peers = list((status.get("Peer") or {}).values())
    if not owner or not pinned or not any(
        p.get("ID") == pinned and p.get("UserID") == owner and phone in (p.get("TailscaleIPs") or [])
        for p in peers
    ):
        return []
    options = []
    for p in peers:
        name = str(p.get("HostName", "")).lower()
        if (
            p.get("UserID") != owner or not p.get("ID") or p.get("ID") == pinned
            or not re.fullmatch(r"zhiji-android-[0-9a-f]{8}", name)
        ):
            continue
        ip = next((ip for ip in (p.get("TailscaleIPs") or []) if address(ip)), "")
        if ip and ip != phone:
            options.append(dict(id=p["ID"], ip=ip, name=name))
    return options


class PhoneAccess:
    def __init__(self, root, cfg):
        self.root = root
        self.host = address(cfg.get("mobile_host"))
        self.peer = address(cfg.get("mobile_peer"))
        valid = self.host and self.peer and self.host != self.peer
        self.url = f"http://{self.host}:{REMOTE}" if valid else ""
        self._lock = threading.Lock()
        self._expires = {}
        with connect(root) as db:
            self._node = local(db, "phone_node", "") if valid else ""
            self._app = local(db, "phone_app", {}) if self._node else {}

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
            reset = not identity or identity != self._node
            with connect(self.root) as db:
                set_local(db, "phone_node", identity)
                if reset:
                    set_local(db, "phone_app", {})
            if reset:
                self._app = {}
            self._node = identity
            self._expires.clear()

    def clients(self):
        pinned, approved = self._node, self._app
        candidates = app_nodes(self.peer, pinned) if pinned and not approved else []
        return dict(approved=approved or None, candidates=candidates)

    def set_client(self, stable):
        """Pin one additional node. Only the desktop loopback API can change it."""
        with self._lock:
            app = {}
            if stable:
                if not self.enabled or self._app:
                    raise ValueError("请先开启手机访问，并解除之前的独立连接。")
                app = next((p for p in app_nodes(self.peer, self._node) if p["id"] == stable), None)
                if not app or node_id(app["ip"]) != stable:
                    raise ValueError("无法核实设备身份，请刷新列表后重试。")
            with connect(self.root) as db:
                set_local(db, "phone_app", app)
            self._app = app
            self._expires.clear()

    def known_address(self, peer):
        return bool(peer and (peer == self.peer or peer == self._app.get("ip")))

    def permits(self, peer, *, fresh=False):
        with self._lock:
            if not self.enabled or not self.known_address(peer):
                return False
            expected = self._node if peer == self.peer else self._app.get("id")
            # Each address has a separate short cache. Revocation invalidates both.
            if fresh or time.monotonic() >= self._expires.get(peer, 0):
                self._expires.pop(peer, None)
                if not expected or node_id(peer) != expected:
                    return False
                self._expires[peer] = time.monotonic() + 30
            return True
