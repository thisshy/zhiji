"""Compile the Windows entry point and bundle only the WebView2 redistributables."""

import hashlib
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
SDK = "1.0.4402.50"
SHA256 = "ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b"


def webview_sdk(out, runtime):
    package = out / f"webview2-{SDK}.nupkg"
    if not package.exists():
        url = (
            "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
            f"{SDK}/microsoft.web.webview2.{SDK}.nupkg"
        )
        with urllib.request.urlopen(url, timeout=90) as response:
            package.write_bytes(response.read())
    if hashlib.sha256(package.read_bytes()).hexdigest() != SHA256:
        raise SystemExit(f"Unexpected WebView2 SDK content: {package}")
    with zipfile.ZipFile(package) as sdk:
        for name in ("Microsoft.Web.WebView2.WinForms.dll", "Microsoft.Web.WebView2.Core.dll"):
            (runtime / name).write_bytes(sdk.read("lib/net462/" + name))
        (runtime / "WebView2Loader.dll").write_bytes(
            sdk.read("runtimes/win-x64/native/WebView2Loader.dll")
        )
        for name in ("LICENSE.txt", "NOTICE.txt"):
            (runtime / ("WebView2-" + name)).write_bytes(sdk.read(name))


def build_desktop(out, web, version):
    target = out / "dist" / "知己"
    runtime = target / "_zhiji"
    runtime.mkdir(parents=True, exist_ok=True)
    webview_sdk(out, runtime)
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    info = out / "Version.cs"
    info.write_text(
        f'[assembly:System.Reflection.AssemblyVersion("{version}.0")]\n'
        f'[assembly:System.Reflection.AssemblyFileVersion("{version}.0")]\n'
        f'[assembly:System.Reflection.AssemblyInformationalVersion("{version}")]\n',
        encoding="utf-8",
    )
    desktop = SOURCE / "desktop"
    subprocess.run(
        [
            str(csc),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/codepage:65001",
            "/optimize+",
            "/reference:Microsoft.VisualBasic.dll",
            "/reference:Microsoft.CSharp.dll",
            "/reference:" + str(runtime / "Microsoft.Web.WebView2.Core.dll"),
            "/reference:" + str(runtime / "Microsoft.Web.WebView2.WinForms.dll"),
            "/win32manifest:" + str(desktop / "app.manifest"),
            "/win32icon:" + str(web / "icon.ico"),
            "/out:" + str(target / "知己.exe"),
            str(info),
            str(desktop / "Zhiji.cs"),
        ],
        check=True,
    )
