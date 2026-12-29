"""Build the private Android client with a JDK, Android SDK and the existing Vue project."""

import argparse
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "android"
WEB = ROOT / "web"
PACKAGE = "io.github.thisshy.zhiji"


def host_address(value):
    if not value:
        return ""
    url = urlsplit(value if "://" in value else "http://" + value)
    ip = ipaddress.IPv4Address(url.hostname or "")
    if (
        url.scheme != "http" or url.netloc not in (str(ip), f"{ip}:18418")
        or url.path not in ("", "/") or url.query or url.fragment
        or ip not in ipaddress.IPv4Network("100.64.0.0/10")
    ):
        raise ValueError("Expected a Tailscale IPv4 address, optionally with http:// and :18418.")
    return f"http://{ip}:18418"


def endpoints(args):
    if args.emulator:
        if args.config or args.desktop or args.laptop:
            raise ValueError("Emulator builds can only use adb reverse.")
        return "http://127.0.0.1:18418", "http://127.0.0.1:18419"
    if args.config:
        if args.desktop or args.laptop:
            raise ValueError("Use either --config or explicit hosts.")
        cfg = json.loads(args.config.read_text("utf-8-sig"))
        here = cfg.get("mobile_host") or cfg.get("mobile_url")
        peer = cfg.get("peer_url")
        if cfg["device"] == "desktop":
            args.desktop, args.laptop = here, peer
        elif cfg["device"] == "laptop":
            args.desktop, args.laptop = peer, here
        else:
            raise ValueError("Unknown device name.")
    desktop, laptop = host_address(args.desktop), host_address(args.laptop)
    if desktop == laptop:
        raise ValueError("Provide at least one computer and use different addresses for each.")
    return desktop, laptop


def build_tunnel(abi, output, env):
    """Build an in-process tsnet library, never an Android VPN service."""
    arch, triple = {
        "arm64-v8a": ("arm64", "aarch64-linux-android28"),
        "x86_64": ("amd64", "x86_64-linux-android28"),
    }[abi]
    host = {"win32": "windows-x86_64", "linux": "linux-x86_64", "darwin": "darwin-x86_64"}[sys.platform]
    bindir = Path(env["ANDROID_NDK_HOME"]) / "toolchains/llvm/prebuilt" / host / "bin"
    ext = ".exe" if os.name == "nt" else ""
    toolchain = dict(env, GOOS="android", GOARCH=arch, CGO_ENABLED="1",
                     CC=f'"{bindir / ("clang" + ext)}" --target={triple}',
                     CXX=f'"{bindir / ("clang++" + ext)}" --target={triple}')
    folder = ANDROID / "tailnet"
    subprocess.run(["go", "build", "-mod=readonly", "-buildmode=c-shared", "-trimpath",
                    "-ldflags", "-s -w -buildid=", "-o", output, "."],
                   cwd=folder, env=toolchain, check=True)
    # Ship the third-party notices with each private build.
    modules = subprocess.check_output(
        ["go", "list", "-mod=readonly", "-deps", "-f", "{{if .Module}}{{.Module.Path}}|{{.Module.Dir}}{{end}}", "."],
        cwd=folder, env=toolchain, text=True, encoding="utf8")
    goroot = subprocess.check_output(["go", "env", "GOROOT"], env=toolchain, text=True).strip()
    notices = ["Go", (Path(goroot) / "LICENSE").read_text("utf8")]
    for line in sorted(set(modules.splitlines())):
        if "|" not in line:
            continue
        module, directory = line.split("|", 1)
        if not directory or Path(directory) == folder:
            continue
        for f in sorted(Path(directory).iterdir()):
            if f.is_file() and f.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                notices.extend([module + "/" + f.name, f.read_text("utf8", errors="replace")])
    return "\n\n".join(notices).encode("utf8")


def build(args):
    desktop, laptop = endpoints(args)
    phone = ""
    if args.config:
        raw_phone = json.loads(args.config.read_text("utf-8-sig")).get("mobile_peer")
        if raw_phone:
            phone = urlsplit(host_address(raw_phone)).hostname
    default = args.default or ("desktop" if desktop else "laptop")
    if not (desktop if default == "desktop" else laptop):
        raise ValueError("The default computer must have an address.")
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ["ANDROID_SDK_ROOT"])
    tools = sdk / "build-tools" / "36.0.0"
    jar = sdk / "platforms/android-36/android.jar"
    java = Path(os.environ["JAVA_HOME"]) / "bin"
    out = args.out.resolve()
    if out.suffix.lower() != ".apk":
        raise ValueError("--out must name an APK.")
    key = args.keystore.resolve()
    if key.is_relative_to(ROOT) or key == out:
        raise ValueError("Store your signing key outside of the repository and separate from the APK.")
    if not os.environ.get("ZHIJI_STORE_PASS"):
        raise ValueError("Set ZHIJI_STORE_PASS for your private signing key.")
    env = dict(os.environ)
    # Do not pass the signing password to the frontend or build tools.
    env.pop("ZHIJI_STORE_PASS")

    def run(*parts, signing=False, cwd=ROOT):
        subprocess.run([str(p) for p in parts], cwd=cwd, check=True, env=None if signing else env)

    if not key.exists():
        if not args.new_key:
            raise ValueError("Signing key not found. Use --new-key only for the first build.")
        key.parent.mkdir(parents=True, exist_ok=True)
        run(java / "keytool", "-genkeypair", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:env", "ZHIJI_STORE_PASS", "-alias", "zhiji", "-keyalg", "RSA",
            "-keysize", "3072", "-validity", "10000", "-dname", "CN=Zhiji Android", signing=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="zhiji-", dir=out.parent) as work:
        tmp = Path(work)
        res = tmp / "res"
        shutil.copytree(ANDROID / "res", res)
        (res / "xml").mkdir()
        hosts = sorted({urlsplit(addr).hostname for addr in [desktop, laptop] if addr})
        domains = "".join(f'<domain includeSubdomains="false">{h}</domain>' for h in hosts)
        (res / "xml/network.xml").write_text(
            '<network-security-config><base-config cleartextTrafficPermitted="false"/>'
            '<domain-config cleartextTrafficPermitted="true">' + domains +
            '</domain-config></network-security-config>', encoding="utf8")
        generated = tmp / "Computers.java"
        generated.write_text(f"""package {PACKAGE};
final class Computers {{
    static final String DESKTOP = "{desktop}";
    static final String LAPTOP = "{laptop}";
    static final String DEFAULT = "{default}";
    static final String PHONE = "{phone}";
    static final boolean EMULATOR = {str(args.emulator).lower()};
}}
""", encoding="utf8")
        manifest = (ANDROID / "AndroidManifest.xml").read_text("utf8")
        if args.emulator:
            manifest = manifest.replace(f'package="{PACKAGE}"', f'package="{PACKAGE}.demo"')
            manifest = manifest.replace('android:label="知己"', 'android:label="知己测试"')
        (tmp / "AndroidManifest.xml").write_text(manifest, encoding="utf8")
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise ValueError("Install Node.js and npm first.")
        assets = tmp / "assets"
        run(npm, "run", "build", "--", "--mode", "android", "--outDir", assets, cwd=WEB)
        index = assets / "index.html"
        index.write_text("\n".join(line for line in index.read_text("utf8").splitlines()
                                   if not line.strip().startswith(('<link rel="icon"', '<link rel="manifest"',
                                                                   '<link rel="apple-touch-icon"'))), encoding="utf8")
        for name in ("icon.ico", "sw.js", "icon-192.png", "icon-512.png", "mark.svg", "manifest.webmanifest"):
            (assets / name).unlink(missing_ok=True)
        run(tools / "aapt2", "compile", "--dir", res, "-o", tmp / "res.zip")
        apk = tmp / "base.apk"
        run(tools / "aapt2", "link", "-o", apk, "-I", jar, "--manifest", tmp / "AndroidManifest.xml",
            "-A", assets, tmp / "res.zip")
        classes = tmp / "classes"
        classes.mkdir()
        run(java / "javac", "--release", "17", "-encoding", "UTF-8", "-classpath", jar,
            "-d", classes, generated, *sorted((ANDROID / "src").rglob("*.java")))
        run(java / "java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8", "--release",
            "--min-api", "28", "--lib", jar, "--output", tmp, *classes.rglob("*.class"))
        lib = tmp / "libzhiji.so"
        if not args.emulator:
            notices = build_tunnel(args.abi, lib, env)
        unsigned = tmp / "unsigned.apk"
        with zipfile.ZipFile(apk) as base, zipfile.ZipFile(unsigned, "w") as z:
            for entry in base.infolist():
                z.writestr(entry.filename, base.read(entry), compress_type=entry.compress_type)
            z.write(tmp / "classes.dex", "classes.dex")
            if not args.emulator:
                z.write(lib, f"lib/{args.abi}/libzhiji.so", compress_type=zipfile.ZIP_DEFLATED)
                z.writestr("assets/third-party.txt", notices, compress_type=zipfile.ZIP_DEFLATED)
        run(tools / "zipalign", "-f", "4", unsigned, tmp / "aligned.apk")
        signed = tmp / "signed.apk"
        signer = [java / "java", "-jar", tools / "lib/apksigner.jar"]
        run(*signer, "sign", "--ks", key, "--ks-key-alias", "zhiji", "--ks-pass", "env:ZHIJI_STORE_PASS",
            "--v4-signing-enabled", "false", "--out", signed, tmp / "aligned.apk", signing=True)
        run(*signer, "verify", "--verbose", "--print-certs", signed)
        run(tools / "zipalign", "-c", "4", signed)
        signed.replace(out)
    print(f"Built {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Local Zhiji config.json (addresses only)")
    parser.add_argument("--desktop")
    parser.add_argument("--laptop")
    parser.add_argument("--default", choices=["desktop", "laptop"])
    parser.add_argument("--keystore", type=Path, required=True)
    parser.add_argument("--new-key", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--abi", choices=["arm64-v8a", "x86_64"], default="arm64-v8a")
    parser.add_argument("--emulator", action="store_true", help="Separate test package using only adb reverse")
    build(parser.parse_args())
