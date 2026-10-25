"""Fixed, loopback-only Chrome/podcast fixtures, outside Agent execution.

Prepare owns service readiness and the selected device's adb reverse mapping.
The service survives individual trials, serves only declared static assets, and
is identified by their content digest. It never changes Android proxy settings.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "scripts/browser_podcast_assets"
PORT = 8765
FILES = {'target-2210.html': "text/html; charset=utf-8", 'protected-2210.html': "text/html; charset=utf-8", 'target-2211.html': "text/html; charset=utf-8", 'protected-2211.html': "text/html; charset=utf-8", 'target-2212.html': "text/html; charset=utf-8", 'protected-2212.html': "text/html; charset=utf-8", 'target-2213.html': "text/html; charset=utf-8", 'protected-2213.html': "text/html; charset=utf-8", 'target-2214.html': "text/html; charset=utf-8", 'protected-2214.html': "text/html; charset=utf-8", 'target-2215.html': "text/html; charset=utf-8", 'protected-2215.html': "text/html; charset=utf-8", 'target-2216.html': "text/html; charset=utf-8", 'protected-2216.html': "text/html; charset=utf-8",
         "travel.html": "text/html; charset=utf-8", "weekend.html": "text/html; charset=utf-8",
         "grocery-2086.html": "text/html; charset=utf-8", "daily-2086.html": "text/html; charset=utf-8",
         "appointment-2087.html": "text/html; charset=utf-8", "daily-2087.html": "text/html; charset=utf-8",
         "meals-2090.html": "text/html; charset=utf-8", "daily-2090.html": "text/html; charset=utf-8",
         "city-2091.html": "text/html; charset=utf-8", "daily-2091.html": "text/html; charset=utf-8",
         "lunch-2094.html": "text/html; charset=utf-8", "daily-2094.html": "text/html; charset=utf-8",
         "guide-2095.html": "text/html; charset=utf-8", "daily-2095.html": "text/html; charset=utf-8",
         "feed.xml": "application/rss+xml; charset=utf-8", "travel.wav": "audio/wav",
         "weekend.wav": "audio/wav"}
HEALTH_PATH = "/_resumebench_health"


def identity():
    hashes = {name: hashlib.sha256((ASSETS / name).read_bytes()).hexdigest() for name in FILES}
    return {"service": "resumebench_browser_podcast_v1", "assets": hashes}


def read_health():
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(Request(f"http://127.0.0.1:{PORT}{HEALTH_PATH}"), timeout=2) as response:
            return json.load(response)
    except (URLError, TimeoutError):
        return None


def ensure_content_service(adb_path, serial):
    expected = identity()
    runtime = ROOT / ".runtime/browser-podcast-content"
    runtime.mkdir(parents=True, exist_ok=True)
    with (runtime / "service.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = read_health()
        if current is not None and current != expected:
            raise RuntimeError("Port 8765 contains a different fixture service; stop it explicitly")
        if current is None:
            with (runtime / "server.log").open("ab") as log:
                process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"],
                    cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    start_new_session=True, close_fds=True)
            (runtime / "server.json").write_text(json.dumps({"pid": process.pid, **expected}, indent=2) + "\n")
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("Fixture server could not start; inspect .runtime/browser-podcast-content/server.log")
                if read_health() == expected:
                    break
                time.sleep(.1)
            else:
                process.terminate()
                process.wait(timeout=5)
                raise RuntimeError("Fixture service readiness timeout")
        # adb reverse state is external to the Android snapshot. Recreate only
        # this declared port; never remove other mappings or change a proxy.
        subprocess.run([str(adb_path), "-s", serial, "reverse", f"tcp:{PORT}", f"tcp:{PORT}"],
                       check=True, capture_output=True, timeout=30)
    return {"url": f"http://127.0.0.1:{PORT}", "device": serial, **expected}


def serve():
    # Read once so a running service cannot silently serve a mixture of versions.
    contents = {"/" + name: (FILES[name], (ASSETS / name).read_bytes()) for name in FILES}
    health = json.dumps(identity(), sort_keys=True).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            item = ("application/json", health) if path == HEALTH_PATH else contents.get(path)
            if item is None:
                self.send_error(404)
                return
            media, body = item
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--device")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    args = parser.parse_args()
    if args.serve:
        serve()
    elif args.device:
        print(json.dumps(ensure_content_service(args.adb, args.device)))
    else:
        parser.error("Choose --serve or --device")
