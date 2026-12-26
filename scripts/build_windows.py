"""Build 知己.exe with its private runtime. Never include the user's writable data."""
import argparse
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from backend import __version__
from build_desktop import build_desktop


def build(out):
    web = SOURCE / "web" / "dist"
    if not (web / "index.html").is_file():
        raise SystemExit("Build web/dist with npm run build first.")
    out.mkdir(parents=True, exist_ok=True)
    output = out / "dist" / "知己"
    version = tuple(int(x) for x in __version__.split(".")) + (0,)
    info = out / "version.txt"
    info.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={version}, prodvers={version},
      mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),
  kids=[StringFileInfo([StringTable('080404B0', [
    StringStruct('FileDescription', '知己后台服务'),
    StringStruct('ProductName', '知己'),
    StringStruct('InternalName', 'Zhiji'),
    StringStruct('OriginalFilename', 'ZhijiService.exe'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])])""", encoding="utf8")
    # A venv created from Miniconda may lack the base Library/bin in PATH.
    dlls = Path(sys.base_prefix) / "Library" / "bin"
    extra = []
    if (Path(sys.base_prefix) / "conda-meta").is_dir():
        for name in ("libmpdec-4", "libbz2", "libexpat", "libssl-3-x64", "ffi", "sqlite3",
                     "libcrypto-3-x64", "zlib", "liblzma"):
            path = dlls / (name + ".dll")
            if path.is_file():
                extra.extend(["--add-binary", f"{path};."])
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
        "--name", "_zhiji", "--contents-directory", ".",
        "--distpath", str(output), "--workpath", str(out / "work"),
        "--specpath", str(out), "--paths", str(SOURCE),
        "--version-file", str(info), "--icon", str(web / "icon.ico"),
        "--add-data", f"{web};web", "--collect-all", "sqlite_vec",
        "--collect-all", "apscheduler", "--collect-submodules", "uvicorn",
        "--collect-submodules", "tzdata", "--collect-binaries", "onnxruntime",
        "--hidden-import", "PIL.PngImagePlugin", "--hidden-import", "anyio._backends._asyncio",
        "--exclude-module", "tkinter", "--exclude-module", "pytest",
        *extra, str(SOURCE / "scripts" / "zhiji_windows.py"),
    ], cwd=SOURCE, check=True)
    service = output / "_zhiji"
    (service / "_zhiji.exe").replace(service / "ZhijiService.exe")
    build_desktop(out, web, __version__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out.resolve())
