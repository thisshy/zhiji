"""Derived views, printable reports and daily local backups."""

from __future__ import annotations

import base64
import hashlib
import html
import os
import re
import sqlite3
import tempfile
import zipfile
from datetime import date, datetime
from functools import lru_cache

from .common import (
    atomic,
    connect,
    device_label,
    dump,
    local,
    prefs,
    records,
    set_local,
    stamp,
    web_dir,
)
from .library import conversations, inventory, owned, visible
from .options import analysis_options, desktop_options


def collections(db):
    threads = owned(db)
    chats = conversations(db, threads)
    approved = {k[9:]: v for k, v in records(db, "feedback") if not k.startswith("feedback:talk:")}
    answers = {v["question"]: v for k, v in records(db, "answer")}
    series = sorted((v for k, v in records(db, "reflection")), key=lambda x: x["date"], reverse=True)
    selected = {key for s in series for key in s["keys"]}
    results = {}
    for kind in ("insight", "question", "memory", "report"):
        values = []
        for k, row in records(db, kind):
            if (
                kind not in ("report", "insight")
                and k not in selected
                and k not in approved
                and k not in answers
                and k not in chats
            ):
                continue
            if not visible(row, threads):
                continue
            if kind in ("insight", "question"):
                row["talk"] = chats.get(k, [])
            if kind in ("insight", "memory"):
                row["feedback"] = approved.get(k, {})
            if kind == "question":
                row["answer"] = answers.get(k)
            values.append(row)
        results["memories" if kind == "memory" else kind + "s"] = sorted(
            values, key=lambda v: (-v["ts"], v.get("order", 0))
        )
    return {**results, "days": series}


def state(store, *, since=""):
    with connect(store.root) as db:
        db.execute("BEGIN")
        # A poll should not resend the entire reading history when nothing changed.
        status = dict(
            search=store.search.status(),
            today=date.today().isoformat(),
            lastScan=local(db, "last_scan", 0),
            lastBackup=local(db, "last_backup", 0),
            lastAnalysis=local(db, "analysis", {}),
            lastModel=local(db, "last_model", {}),
            analysisOptions=analysis_options(db).model_dump(),
            desktop=desktop_options(db).model_dump(),
            running=store.running.copy(),
            talkStatus=store.talk_status.copy(),
            mobileEnabled=store.phone.enabled,
        )
        revision = db.execute("SELECT coalesce(max(seq),0) FROM replica").fetchone()[0]
        token = dump([revision, status, getattr(store, "mobile_ready", False), store.device])
        status["rev"] = hashlib.sha256(token.encode()).hexdigest()[:24]
        if since == status["rev"]:
            return None
        items = inventory(db)
        # A membership change invalidates open search results and original excerpts.
        status["libraryRev"] = hashlib.sha256(
            dump([(t["id"], t["owner"], t["updated"]) for t in items]).encode()
        ).hexdigest()[:24]
        mine = [t for t in items if t["owner"] == "mine"]
        total = db.execute(
            "SELECT count(*) FROM replica WHERE kind='message' AND deleted=0"
        ).fetchone()[0]
        stats = dict(
            total=total,
            threads=len(mine),
            archived=sum(t["archived"] for t in mine),
            unknown=sum(t["owner"] == "unknown" for t in items),
            other=sum(t["owner"] == "other" for t in items),
            since=min((t.get("created", t["updated"]) for t in mine), default=0),
        )
        return dict(
            **collections(db),
            prefs=prefs(db, store.cfg.get("default_name")),
            stats=stats,
            device=store.device,
            deviceName=device_label(store.device),
            remoteUrl=store.phone.url,
            **status,
        )


@lru_cache(maxsize=2)
def _paper_image(name):
    """Use the bundled cover in standalone exports, with a text-only fallback."""
    asset = next((web_dir() / "assets").glob(name + "-*.webp"), None)
    if not asset:
        return "none"
    try:
        image = base64.b64encode(asset.read_bytes()).decode("ascii")
        return f'url("data:image/webp;base64,{image}")'
    except OSError:
        return "none"


def report_html(report):
    esc = html.escape
    title = esc(report["title"])
    period = "年度回忆录" if len(report["period"]) == 4 else "月度回顾"
    blocks = []
    for i, part in enumerate(report["sections"], 1):
        refs = "".join(
            f"<li><time>{datetime.fromtimestamp(r['ts']):%m.%d}</time>{esc(r['title'])}</li>"
            for r in part["refs"]
        )
        blocks.append(
            f"<section><h2><b>{i:02d}</b>{esc(part['title'])}</h2>"
            f'<p>{esc(part["lead"])}</p><ul aria-label="对话依据">{refs}</ul></section>'
        )
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<title>{title} · 知己</title><style>
:root{{--paper:#fffefa;--desk:#f5f6ef;--ink:#193c34;--prose:#324b43;--muted:#586e65;--rule:#dee6da;
--art:{_paper_image("dawn")};--veil:#fff6e5;--green:#106754}}
@media screen and (prefers-color-scheme:dark){{
:root{{--paper:#18282e;--desk:#101c22;--ink:#eff7f0;--prose:#c9d7d5;--muted:#a8c0ba;--rule:#31474c;
--art:{_paper_image("night")};--veil:#071c2b;--green:#93dcc4}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--desk);color:var(--prose);font:16px/1.95 "Noto Sans SC","Microsoft YaHei",sans-serif}}
main{{max-width:818px;background:var(--paper);margin:48px auto;overflow:hidden;border:1px solid var(--rule);border-radius:20px}}
header{{padding:40px 7%;min-height:285px;background:linear-gradient(90deg,var(--veil),transparent 80%),var(--art) right center/cover,var(--veil)}}
header div,header small,b{{color:var(--green);font-size:14px;font-weight:500;letter-spacing:.04em}}
header small{{font-size:13px}}h1,h2{{font-family:"STZhongsong","Songti SC","SimSun",serif;color:var(--ink);line-height:1.54}}
h1{{font-size:31px;max-width:64%;margin:20px 0 10px;text-wrap:balance}}
h2{{font-size:22px;margin:0 0 10px;display:flex;align-items:baseline;gap:17px}}
h2 b{{flex:none;white-space:nowrap;font:19px Georgia,serif}}
article{{margin:0 7%}}section,footer{{border-top:1px solid var(--rule);padding:26px 0}}
section{{break-inside:avoid}}p{{white-space:pre-wrap;margin:0}}.intro{{padding:29px 0;font-size:17px;font-weight:500;color:var(--ink)}}
ul,footer{{font-size:13px;color:var(--muted)}}ul{{padding-left:13px;border-left:2px solid var(--rule);list-style:none;margin:18px 0 0}}
time{{margin-right:12px;font-variant-numeric:tabular-nums}}main{{overflow-wrap:anywhere}}
@media(max-width:820px){{main{{border:0;border-radius:0;margin:0 auto}}}}
@media(max-width:590px){{header{{padding:28px 6% 90px;min-height:245px;background:linear-gradient(var(--veil) 32%,transparent 87%),linear-gradient(90deg,var(--veil),transparent 90%),var(--art) right bottom/auto 69% no-repeat,var(--veil)}}
h1{{font-size:24px;max-width:100%}}article{{margin:0 6%}}h2{{font-size:20px}}}}
@media print{{body,main{{background:white;margin:0;border:0;max-width:none}}header{{background:none;min-height:auto;padding:0 0 1em}}
h1{{max-width:none}}article{{margin:0}}section,footer,.intro{{padding:15px 0}}body{{font-size:11pt}}h2{{font-size:15pt}}}}
</style></head><body><main><header><div>知己　/　{period}</div>
<h1>{title}</h1><small>{esc(report["start"])}　—　{esc(report["end"])}</small></header>
<article><p class="intro">{esc(report["lead"])}</p>{"".join(blocks)}
<footer>私人回顾 · 据选取的 Codex 对话生成，文中判断可在知己中核对。</footer>
</article></main></body></html>"""


def publish_files(root):
    with connect(root) as db:
        data = collections(db)
    valid = set()
    for report in data["reports"]:
        if not re.fullmatch(r"\d{4}(-\d{2})?", report["period"]):
            continue
        path = root / "reports" / f"知己-{report['period']}.html"
        output = report_html(report)
        if not path.exists() or path.read_text("utf-8") != output:
            atomic(path, output)
        valid.add(path)
    # Only app-owned generated reports can be withdrawn on author reassignment.
    for p in (root / "reports").glob("知己-*.html"):
        if re.fullmatch(r"知己-\d{4}(-\d{2})?\.html", p.name) and p not in valid:
            if "私人回顾 · 据选取的 Codex 对话生成" in p.read_text("utf-8", errors="ignore"):
                p.unlink(missing_ok=True)
    lines = [
        "# 知己 · 已确认的长期记忆",
        "",
        "这份文件由知己生成，只收录本人已确认的记忆。请在应用中更正。",
        "",
    ]
    for item in data["memories"]:
        fb = item["feedback"]
        if fb.get("vote") == "agree":
            lines.extend(
                [
                    f"## {item['title']}",
                    "",
                    fb.get("note") or item["lead"],
                    "",
                    "依据 · " + "、".join(i["title"] for i in item["refs"]),
                    "",
                ]
            )
    path = root / "memory" / "已确认记忆.md"
    text = "\n".join(lines)
    if not path.exists() or path.read_text("utf-8") != text:
        atomic(path, text)


def backup(root, force=False):
    today = date.today().isoformat()
    folder = root / "backup"
    folder.mkdir(exist_ok=True)
    out = folder / ("zhiji-" + today + ".zip")
    if out.is_file() and not force:
        return
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        dst = os.path.join(tmp, "zhiji.db")
        snapshot = sqlite3.connect(dst)
        try:
            with connect(root) as db:
                db.backup(snapshot, pages=512)
            snapshot.execute("PRAGMA secure_delete=ON")
            with snapshot:
                snapshot.execute("DROP TABLE IF EXISTS sessions")  # Legacy credential hashes stay out of backups.
                snapshot.execute("DELETE FROM settings WHERE k='phone_node'")
            if snapshot.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise OSError("备份校验失败")
        finally:
            snapshot.close()
        temp = os.path.join(tmp, "backup.zip")
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
            z.write(dst, "zhiji.db")
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:
                raise OSError("压缩包校验失败")
        os.replace(temp, out)
    with connect(root) as db:
        set_local(db, "last_backup", stamp())
    recent = [
        v
        for v in sorted(folder.glob("zhiji-*.zip"))
        if re.fullmatch(r"zhiji-\d{4}-\d\d-\d\d\.zip", v.name)
    ]
    for old in recent[:-14]:
        old.unlink(missing_ok=True)
