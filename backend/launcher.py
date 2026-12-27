"""Desktop shortcut, quiet tray and two tightly scoped HTTP listeners."""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import threading
import urllib.request

from .common import PORT, REMOTE, ROOT, connect, local, web_dir

HOME = f"http://127.0.0.1:{PORT}/"


def already():
    try:
        req = urllib.request.Request(HOME + "api/hello", headers={"X-Zhiji": "1"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=2) as r:
            return json.load(r).get("name") == "zhiji"
    except (OSError, ValueError):
        return False


def desktop(*args):
    """Open or signal the single Windows window without touching a browser profile."""
    exe = ROOT / "知己.exe"
    if not exe.is_file():
        logging.error("Desktop host is not installed")
        return
    subprocess.Popen([str(exe), *args], cwd=ROOT)


def main():
    if "--quiet" not in sys.argv and (ROOT / "知己.exe").is_file():
        desktop()
        return
    if already():
        return
    (ROOT / "logs").mkdir(exist_ok=True)
    h = logging.handlers.RotatingFileHandler(
        ROOT / "logs" / "zhiji.log", maxBytes=1048576, backupCount=3, encoding="utf8"
    )
    logging.basicConfig(
        level=logging.WARNING, handlers=[h], format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    os.chdir(ROOT / "app")
    import uvicorn
    from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    from .server import create_app
    from .tasks import Worker

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("知己")
    lock = QLockFile(str(ROOT / "data" / "service.lock"))
    if not lock.tryLock(100):
        return
    worker = Worker()

    class Events(QObject):
        notify = Signal(str)

    bus = Events()
    worker.notify = bus.notify.emit
    tray = QSystemTrayIcon(QIcon(str(web_dir() / "icon.ico")), app)
    tray.setToolTip("知己 · 私人思考与记忆")
    bus.notify.connect(
        lambda message: tray.showMessage(
            "知己", message, QSystemTrayIcon.MessageIcon.Information, 5500
        )
    )
    menu = QMenu()
    menu.addAction("打开知己", lambda: desktop())
    update = menu.addAction("更新本机对话", lambda: worker.queue("refresh", worker.refresh))
    menu.aboutToShow.connect(lambda: update.setEnabled(not worker.paused))
    menu.addAction("手机访问", lambda: desktop("--link"))
    menu.addAction("打开数据目录", lambda: os.startfile(str(ROOT)))
    menu.addSeparator()
    menu.addAction("退出知己", app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: desktop() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None
    )
    tray.messageClicked.connect(lambda: desktop())
    tray.show()
    servers = {}
    worker.mobile_ready = False

    def listen(host, port, mobile):
        http = create_app(worker, mobile=mobile)
        server = uvicorn.Server(
            uvicorn.Config(
                http,
                host=host,
                port=port,
                log_config=None,
                access_log=False,
                proxy_headers=False,
                ws="none",
                lifespan="off",
                timeout_keep_alive=8,
                server_header=False,
            )
        )
        servers[port] = server

        def run():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind((host, port))
                server.run(sockets=[sock])
            except OSError as exc:
                logging.warning("Server %d unavailable (%s)", port, exc.errno)
            finally:
                sock.close()
                servers.pop(port, None)

        threading.Thread(target=run, daemon=True).start()
        return server

    def refresh_mobile():
        ip = worker.phone.host
        if worker.phone.url:
            if REMOTE not in servers:
                listen(ip, REMOTE, True)
            worker.mobile_ready = bool(getattr(servers.get(REMOTE), "started", False))

    listen("127.0.0.1", PORT, False)
    refresh_mobile()
    QTimer.singleShot(2500, refresh_mobile)
    timer = QTimer()
    timer.timeout.connect(refresh_mobile)
    timer.start(60000)
    # A cooperative stop file is used by the updater, never an exposed HTTP route.
    stopfile = ROOT / "app" / "restart.request"
    stopfile.unlink(missing_ok=True)
    control = QTimer()
    closed = ROOT / "app" / "window.closed"
    window_gone = False

    def check_exit():
        nonlocal window_gone
        if stopfile.exists():
            app.quit()
        elif closed.exists() and not worker.running:
            with connect(ROOT) as db:
                keep_running = local(db, "background", True)
            if closed.exists():
                closed.unlink(missing_ok=True)
                if not keep_running:
                    window_gone = True
                    app.quit()

    control.timeout.connect(check_exit)
    control.start(1000)
    worker.start()
    try:
        app.exec()
    finally:
        tray.hide()
        if not window_gone:
            desktop("--close")
        worker.scheduler.shutdown(wait=False)
        for server in list(servers.values()):
            server.should_exit = True
        stopfile.unlink(missing_ok=True)
        lock.unlock()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Unable to launch")
        raise
