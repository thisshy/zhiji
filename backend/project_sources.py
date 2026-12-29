"""Read small, attributed project notes only from a desktop-approved directory."""

from __future__ import annotations

import base64
import json
import os
import re
import stat
import subprocess
import threading
import time
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .common import scrub


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal["local", "ssh", "wsl"] = "local"
    path: str = Field(min_length=1, max_length=1024)
    host: str = Field(default="", max_length=128)
    distro: str = Field(default="", max_length=64)


# The same allowlist and budgets are used on both sides of the SSH connection.
_SKIP = re.compile(
    r"^\.|[\x00-\x1f\\:<>|?*\x7f]|[. ]$|password|secret|token|credential|auth|private|"
    r"config|settings|密钥|密码|口令|凭据|账号|隐私|配置|机密|备份|"
    r"(?:^|[._ -])(?:keys?|certs?|env|ssh|backup|creds|passwd)(?:[._ -]|$)|"
    r"^(?:node_modules|__pycache__|build|dist|target|venv|vendor|datasets?|checkpoints?|"
    r"tests?|fixtures|logs?|examples?|credentials|backups?|cache|"
    r"appdata|programdata|windows|program files(?: \(x86\))?)$",
    re.I,
)
_DOCUMENT = re.compile(
    r"^(?:readme|changelog|todo)$|\.tex$|"
    r"(?:readme|changelog|progress|status|summary|reports?|results?|findings?|notes?|"
    r"experiment|manuscript|draft|paper|abstract|discussion|todo|milestone|research|"
    r"进[度展]|记录|报告|总结|结果|手稿|论文|实验|研究|计划|汇报|摘要|项目|讨论|周报|说明)"
    r".*\.(?:md|markdown|rst|txt)$",
    re.I,
)
_SENSITIVE = re.compile(
    r"\x00|-----BEGIN [^-]{0,30}PRIVATE KEY-----|"
    r"(?m:^\s*(?:export\s+)?(?:[a-z0-9_]*(?:api_?key|password|secret|token)|密码|密钥)\s*[:=])",
    re.I,
)
_FILES, _BYTES, _CHARS = 6, 512 * 1024, 1000
_ENTRIES, _DEPTH = 1000, 2
_TIMEOUT = 16
_ALIAS = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]*")
_UNSAFE = (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM |
           stat.FILE_ATTRIBUTE_OFFLINE | stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _safe_parts(parts):
    return all(p and not _SKIP.search(p) and scrub(p) == p and
               not (os.name == "nt" and re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", p, re.I))
               for p in parts)


def _unsafe(meta):
    return stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & _UNSAFE


def _local_root(folder):
    if not folder.is_absolute() or not folder.name or not _safe_parts(folder.parts[1:]):
        raise ValueError("请填写完整的本机项目目录，不能选磁盘根目录、隐藏目录或配置目录。")
    if os.name == "nt":
        import ctypes

        if (not re.fullmatch("[A-Za-z]:", folder.drive) or
                ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) not in (2, 3)):
            raise ValueError("请选择本机磁盘上的项目目录。网络目录请改用 SSH。")
    if folder in (Path.home(), *Path.home().parents):
        raise ValueError("请选择项目自己的文件夹，不能选整个用户目录。")
    try:
        for part in reversed((folder, *folder.parents[:-1])):
            meta = part.lstat()
            if _unsafe(meta) or not stat.S_ISDIR(meta.st_mode):
                raise ValueError("目录中不能有软链接、联接或隐藏文件夹。")
    except OSError:
        raise ValueError("无法打开这个目录，请检查路径和读取权限。") from None


def _linux_path(value):
    if not isinstance(value, str) or not value.startswith("/") or value.startswith("//"):
        raise ValueError("请使用服务器上的绝对项目路径。")
    folder = PurePosixPath(value)
    if folder == PurePosixPath("/") or not _safe_parts(folder.parts[1:]):
        raise ValueError("不能选根目录、隐藏目录或包含上级跳转的路径。")
    return folder


def validate_source(source: Source, *, allowed_roots=()) -> Source:
    """allowed_roots is the private allowlist for this exact SSH connection, never UI input."""
    source = Source.model_validate(source)
    if source.kind == "local":
        if source.host or source.distro:
            raise ValueError("本机目录不需要 SSH 主机。")
        folder = Path(source.path)
        _local_root(folder)
        return source.model_copy(update={"path": str(folder)})
    if not _ALIAS.fullmatch(source.host):
        raise ValueError("请填写已配置的 SSH 主机别名，不含用户名、端口或命令。")
    if source.distro and (source.kind != "wsl" or not _ALIAS.fullmatch(source.distro)):
        raise ValueError("请填写正确的 WSL 发行版名称。")
    folder = _linux_path(source.path)
    if not isinstance(allowed_roots, (list, tuple, set)) or not any(
        folder.is_relative_to(_linux_path(root)) for root in allowed_roots
    ):
        raise ValueError("该目录不在本机为此主机允许的科研目录范围内。")
    return source.model_copy(update={"path": str(folder)})


def _check(stop, deadline):
    if stop is not None and stop.is_set():
        raise ValueError("已停止读取项目目录。")
    if time.monotonic() >= deadline:
        raise ValueError("读取目录超时，请缩小范围或检查连接。")


def _local(folder, stop, deadline):
    queue = [(folder, 0)]
    files = []
    remaining = _ENTRIES
    for directory, depth in queue:
        _check(stop, deadline)
        if not remaining:
            break
        try:
            _local_root(directory)
            with os.scandir(directory) as children:
                for child in children:
                    _check(stop, deadline)
                    if not remaining:
                        break
                    remaining -= 1
                    if not _safe_parts([child.name]):
                        continue
                    try:
                        meta = child.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if _unsafe(meta):
                        continue
                    if stat.S_ISDIR(meta.st_mode):
                        if depth < _DEPTH and len(queue) < 40:
                            queue.append((Path(child.path), depth + 1))
                    elif stat.S_ISREG(meta.st_mode) and _DOCUMENT.search(child.name) and 0 < meta.st_size <= _BYTES:
                        files.append((meta.st_mtime, Path(child.path)))
        except (OSError, ValueError):
            if not depth:
                raise ValueError("无法读取本机项目目录，请检查权限。") from None
    rows = []
    for _, path in sorted(files, reverse=True)[: _FILES * 3]:
        _check(stop, deadline)
        try:
            _local_root(path.parent)
            before = path.lstat()
            if _unsafe(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > _BYTES:
                continue
            with path.open("rb") as stream:
                current = os.fstat(stream.fileno())
                if not os.path.samestat(before, current) or current.st_nlink != 1:
                    continue
                _local_root(path.parent)
                content = stream.read(_BYTES + 1)
            if len(content) > _BYTES:
                continue
            text = content.decode("utf-8-sig").strip()
            if not text or _SENSITIVE.search(text):
                continue
            rows.append(dict(name=path.relative_to(folder).as_posix(), text=text, ts=int(current.st_mtime)))
            if len(rows) == _FILES:
                break
        except (OSError, ValueError):
            continue
    return rows


# A fixed isolated Python reader goes to stdin. No project code is loaded or
# stored. Open every path component relative to a trusted directory descriptor.
_REMOTE = r"""
import base64, json, os, re, signal, stat
signal.alarm(8)
root, skip, doc, sensitive, count, size, chars, remaining, limit = json.loads(base64.b64decode(payload))
skip, doc, sensitive = [re.compile(x, re.I) for x in (skip, doc, sensitive)]
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
def directory(parts):
    fd = os.open("/", flags)
    try:
        for part in parts:
            new = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = new
        return fd
    except Exception:
        os.close(fd)
        raise

paths, candidates, rows = [()], [], []
for parts in paths:
    if remaining <= 0:
        break
    try:
        fd = directory(tuple(root) + parts)
    except OSError:
        if not parts:
            raise
        continue
    try:
        with os.scandir(fd) as children:
            for child in children:
                if remaining <= 0:
                    break
                remaining -= 1
                if skip.search(child.name):
                    continue
                try:
                    info = child.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISDIR(info.st_mode) and len(parts) < limit and len(paths) < 40:
                    paths.append(parts + (child.name,))
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and doc.search(child.name) and 0 < info.st_size <= size:
                    candidates.append((info.st_mtime, parts, child.name))
    finally:
        os.close(fd)
for _, parts, name in sorted(candidates, reverse=True)[:count*3]:
    try:
        parent = directory(tuple(root) + parts)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        finally:
            os.close(parent)
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > size:
                continue
            content = file.read(size + 1)
        if len(content) > size:
            continue
        text = content.decode("utf-8-sig").strip()
        if not text or sensitive.search(text):
            continue
        if len(text) > chars:
            text = text[:chars*2//3] + "\n…\n" + text[-(chars//3-3):]
        rows.append(dict(name="/".join(parts + (name,)), text=text, ts=int(info.st_mtime)))
        if len(rows) == count:
            break
    except (OSError, ValueError):
        continue
print(json.dumps(rows, ensure_ascii=True))
"""


def _request(source):
    settings = [PurePosixPath(source.path).parts[1:], _SKIP.pattern, _DOCUMENT.pattern,
                _SENSITIVE.pattern, _FILES, _BYTES, _CHARS, _ENTRIES, _DEPTH]
    encoded = base64.b64encode(json.dumps(settings).encode("ascii"))
    return b"payload = b'" + encoded + b"'\n" + _REMOTE.encode("utf8")


def _command(source):
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if source.kind == "wsl":
        command = [str(system / "wsl.exe")]
        if source.distro:
            command += ["--distribution", source.distro]
        command += ["--exec", "/usr/bin/ssh"]
    else:
        command = [str(system / "OpenSSH/ssh.exe") if os.name == "nt" else "/usr/bin/ssh"]
    return command + [
        "-T", "-a", "-x", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
        "-oUpdateHostKeys=no", "-oClearAllForwardings=yes", "-oPermitLocalCommand=no",
        "-oControlMaster=no", "-oControlPath=none", "-oConnectTimeout=6", "-oRemoteCommand=none",
        source.host, "python3", "-I", "-S", "-B", "-X", "utf8", "-",
    ]


def _remote(source, stop, deadline):
    limit = 128 * 1024
    reply = []

    def exchange():
        # Bound both pipes, including a server that never reads stdin.
        try:
            with process.stdin, process.stdout:
                process.stdin.write(_request(source))
                process.stdin.close()
                reply.append(process.stdout.read(limit + 1))
        except OSError:
            pass

    try:
        process = subprocess.Popen(
            _command(source), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            thread = threading.Thread(target=exchange, daemon=True)
            thread.start()
            while thread.is_alive() or process.poll() is None:
                _check(stop, deadline)
                if reply and len(reply[0]) > limit:
                    raise ValueError("服务器返回内容超出限制。")
                if thread.is_alive():
                    thread.join(0.1)
                else:
                    time.sleep(0.05)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("无法启动 SSH，请检查本机 OpenSSH 或 WSL。") from None
    if process.returncode or not reply:
        raise ValueError("读取失败，请核对 SSH 免密连接、已信任的主机、目录权限和远端 Python 3。")
    try:
        if len(reply[0]) <= limit:
            rows = json.loads(reply[0])
            if isinstance(rows, list) and len(rows) <= _FILES:
                return rows
    except (ValueError, RecursionError):
        pass
    raise ValueError("服务器返回的项目资料格式无效。")


def scan(source: Source, *, stop=None, allowed_roots=()) -> list[dict]:
    deadline = time.monotonic() + _TIMEOUT
    _check(stop, deadline)
    source = validate_source(source, allowed_roots=allowed_roots)
    _check(stop, deadline)
    if source.kind == "local":
        rows = _local(Path(source.path), stop, deadline)
    else:
        rows = _remote(source, stop, deadline)
    _check(stop, deadline)
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name, text, ts = row.get("name"), row.get("text"), row.get("ts")
        if not isinstance(name, str) or len(name) > 384 or not _safe_parts(name.split("/")):
            continue
        if not _DOCUMENT.search(name.split("/")[-1]) or not isinstance(text, str) or _SENSITIVE.search(text):
            continue
        if not isinstance(ts, int) or not 0 <= ts < 253402300800:
            continue
        text = scrub(text)
        if len(text) > _CHARS:
            text = text[: _CHARS * 2 // 3] + "\n…\n" + text[-(_CHARS // 3 - 3):]
        if text:
            result.append(dict(name=name, text=text, ts=ts))
    return result
