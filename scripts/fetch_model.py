"""Install the pinned local BGE files. This script never opens a user database."""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.retrieval import MODEL, MODEL_FILES, verified

REVISION = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
SOURCE = f"https://huggingface.co/Xenova/{MODEL}/resolve/{REVISION}"


def install(models: Path, check: bool = False) -> None:
    target = models / MODEL
    for filename, (size, checksum) in MODEL_FILES.items():
        path = target / filename
        if verified(path):
            print(f"已校验 {filename}")
            continue
        if check:
            raise SystemExit(f"文件缺失或校验失败 {path}")
        target.mkdir(parents=True, exist_ok=True)
        remote = f"onnx/{filename}" if filename.endswith(".onnx") else filename
        print(f"正在下载 {remote}", flush=True)
        with tempfile.TemporaryDirectory(dir=target) as staging:
            temp = Path(staging) / filename
            digest = hashlib.sha256()
            with (
                urllib.request.urlopen(f"{SOURCE}/{remote}", timeout=120) as response,
                temp.open("wb") as f,
            ):
                while block := response.read(256 * 1024):
                    if f.tell() + len(block) > size:
                        raise SystemExit(f"下载内容大于预期 {filename}")
                    digest.update(block)
                    f.write(block)
            if temp.stat().st_size != size or digest.hexdigest() != checksum:
                raise SystemExit(f"下载校验失败 {filename}")
            temp.replace(path)
        print(f"已安装 {filename}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="安装知己本地中文检索模型")
    parser.add_argument("--models", type=Path, default=ROOT.parent / "app" / "models")
    parser.add_argument("--check", action="store_true", help="离线校验文件，不联网")
    args = parser.parse_args()
    install(args.models, args.check)
