"""Private classification preferences. Suggestions depend only on local titles."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .common import atomic, config, connect
from .library import classify, inventory


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_names: list[str] = Field(max_length=200)
    exclude_names: list[str] = Field(max_length=200)
    owner_patterns: list[str] = Field(max_length=60)
    exclude_patterns: list[str] = Field(max_length=60)
    memory_exclusions: list[str] = Field(max_length=200)


def current(root):
    cfg = config(root)
    return {key: cfg.get(key, []) for key in Rules.model_fields}


def save(worker, rules):
    updates = {}
    for key, values in rules.model_dump().items():
        cleaned = list(dict.fromkeys(v.strip() for v in values if v.strip()))
        if key.endswith("patterns"):
            for v in cleaned:
                try:
                    if len(v) > 1500 or re.compile(v, re.I).search(""):
                        raise ValueError("模式过长或能匹配空文本，请检查。")
                except (re.error, OverflowError, RecursionError):
                    raise ValueError("正则表达式有误，请检查括号和转义。") from None
        elif any(len(t) > 120 for t in cleaned):
            raise ValueError("单个关键词请控制在 120 个字内。")
        updates[key] = cleaned
    with worker.history.lock:
        path = Path(worker.root) / "profile.json"
        prior = json.loads(path.read_text("utf-8-sig")) if path.is_file() else {}
        atomic(path, json.dumps({**prior, **updates}, ensure_ascii=False, indent=2))
        worker.cfg.update(updates)
        worker.history.profile.update(updates)
    return updates


def tokens(title):
    words = set(re.findall(r"[a-z][a-z0-9-]{2,}", title.lower()))
    for word in re.findall(r"[\u4e00-\u9fff]+", title):
        words.update(word[i : i + 3] for i in range(len(word) - 2))
    return words


def suggestions(worker):
    with connect(worker.root) as db:
        items = inventory(db)
    seen = defaultdict(Counter)
    for item in items:
        if item["owner"] != "unknown":
            for token in tokens(item["title"]):
                seen[token][item["owner"]] += 1
    results = []
    for item in items:
        if item["owner"] != "unknown" or item["manual"]:
            continue
        owner, reason = classify(item["title"], [], worker.history.profile)
        if owner == "unknown":
            signals = set()
            for term in tokens(item["title"]):
                count = seen[term]
                if len(count) == 1 and max(count.values()) >= 2:
                    signals.add(next(iter(count)))
            if len(signals) != 1:
                continue
            owner = signals.pop()
            reason = "标题用词与至少两段已分类对话相同，请核对"
        results.append(dict(id=item["id"], owner=owner, reason=reason))
    return results
