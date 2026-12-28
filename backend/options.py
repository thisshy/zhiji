"""Settings that belong to this computer, kept outside the shared records."""

from __future__ import annotations

import os
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import local, set_local


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Option):
    # An empty model follows this computer's Codex configuration. Empty effort follows
    # the selected model's recommendation, or Codex if the model is also automatic.
    model: str = Field(default="", max_length=120, pattern=r"^[a-zA-Z0-9._:/-]*$")
    effort: str = Field(default="medium", max_length=32, pattern=r"^[a-z0-9_-]*$")


class Access(Option):
    """Local model context, thread persistence and explicit desktop handoff."""

    agents: bool = False
    codexMemory: bool = False
    memoryScope: Literal["mine", "native"] = "mine"
    ownMemory: bool = True
    history: bool = True
    feedback: bool = True
    writeMemory: bool = False
    keepThreads: bool = False
    actions: bool = False

    @model_validator(mode="after")
    def validate_session(self):
        if self.writeMemory and not self.keepThreads:
            raise ValueError("Codex 生成记忆需要先保留会话。")
        if self.keepThreads and not self.agents:
            raise ValueError("Codex 的持久会话会读取全局 AGENTS.md，请先允许读取。")
        return self


class AnalysisOptions(Option):
    access: Access = Field(default_factory=Access)
    daily: Profile = Field(default_factory=Profile)
    report: Profile = Field(default_factory=Profile)
    same: bool = True
    count: int = Field(default=3, ge=1, le=3)
    focus: Literal["均衡", "科研", "职业", "学习", "工作", "生活", "成长"] = "均衡"
    tone: Literal["自然", "直率", "温和"] = "自然"
    letters: bool = True
    intervalDays: int = Field(default=1, strict=True, ge=1, le=365)
    autoReport: bool = True
    outcomes: bool = True

    def for_run(self, period):
        return self.report if period and not self.same else self.daily

    def instructions(self):
        tone = {
            "自然": "",
            "直率": "有分歧就开门见山，拿事实说话，别先表扬再批评。",
            "温和": "语气柔和，先听他关心什么，有分歧也如实说。",
        }[self.tone]
        focus = (
            ""
            if self.focus == "均衡"
            else f"证据充足时优先关注{self.focus}，没有相关材料时不要硬凑。"
        )
        return "\n" + tone + focus if tone or focus else ""


def analysis_options(db):
    return AnalysisOptions.model_validate(local(db, "analysis_options", {}))


def next_analysis_day(db, today, interval_days):
    """Anchor the interval to completed daily results, including manual or imported ones."""
    key = db.execute(
        "SELECT max(k) FROM replica WHERE kind='reflection' AND deleted=0 AND k<=?",
        ("reflection:" + today,),
    ).fetchone()[0]
    if not key:
        return today
    last = date.fromisoformat(key.removeprefix("reflection:"))
    return max(today, (last + timedelta(days=interval_days)).isoformat())


class DesktopOptions(Option):
    background: bool
    startup: bool


def desktop_options(db):
    startup = (
        Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/知己.lnk"
    )
    return DesktopOptions(background=local(db, "background", True), startup=startup.is_file())


def save_desktop(root, db, options):
    old = desktop_options(db)
    if old == options:
        return
    if old.startup or options.startup:
        mode = ("tray" if options.background else "window") if options.startup else "off"
        # Only the signed-in user's own shortcut is managed by the Windows host.
        subprocess.run(
            [str(root / "知己.exe"), "--startup", mode],
            cwd=root,
            timeout=10,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    set_local(db, "background", options.background)
