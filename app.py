"""YTracklist: build a YouTube Music playlist from a .txt, .md or .csv file.

Run `python app.py`, then use the page it opens. Only this computer can reach it.
"""
import argparse
import json
import os
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ytmusicapi import YTMusic

import matcher
import parser
from account import Account, UserError

PAGE = Path(__file__).parent / "static" / "index.html"
MAX_BODY = 5_000_000

account = Account()
_lock = threading.Lock()
_search_client = None


def search_client():
    """Searching needs no sign-in, so it never touches the user's account."""
    global _search_client
    with _lock:
        if _search_client is None:
            client = YTMusic()
            client.base_headers  # fetch the visitor ID once, before threads share it
            _search_client = client
        return _search_client


def status(_=None):
    problem = None
    with _lock:
        try:
            account.restore()
        except UserError as e:
            problem = str(e)
    return {"connected": bool(account.client), "name": account.name, "problem": problem}


def connect(data):
    with _lock:
        account.connect(data["request"])
    return status()


def disconnect(_):
    with _lock:
        account.disconnect()
    return status()


def parse(data):
    try:
        tracks = parser.parse(data["filename"], data["text"])
    except ValueError as e:
        raise UserError(str(e)) from e
    if not tracks:
        raise UserError("No songs found in that file. Put one song per line, such as “Queen - Bohemian Rhapsody”.")
    return {"tracks": tracks}


def match(data):
    return matcher.match(search_client(), data["track"])


def search(data):
    """Manual search from the review list. Shows results in YouTube Music's order."""
    track = parser.parse_line(data["query"])
    if not track:
        raise UserError("Type a song name or paste a YouTube link.")
    return {"options": matcher.match(search_client(), track)["options"]}


def create(data):
    with _lock:
        return account.create_playlist(data["name"], data.get("privacy", "PRIVATE"), data["videoIds"])


ROUTES = {"/api/status": status, "/api/connect": connect, "/api/disconnect": disconnect,
          "/api/parse": parse, "/api/match": match, "/api/search": search, "/api/create": create}


class Handler(BaseHTTPRequestHandler):
    def _allowed(self):
        # Stops other websites from driving this server through the user's browser.
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self):
        if not self._allowed():
            return self._send(403, b"Forbidden", "text/plain")
        if self.path != "/":
            return self._send(404, b"Not found", "text/plain")
        self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not self._allowed() or self.headers.get("Content-Type") != "application/json":
            return self._json(403, {"error": "Forbidden"})
        if length > MAX_BODY:
            self.close_connection = True
            return self._json(413, {"error": "That file is too large. The limit is about 5 MB."})
        route = ROUTES.get(self.path)
        if not route:
            return self._json(404, {"error": "Not found"})
        try:
            self._json(200, route(json.loads(self.rfile.read(length) or b"{}")))
        except UserError as e:
            self._json(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self._json(502, {"error": "YouTube Music didn't respond as expected. Try again."})

    def _json(self, code, data):
        self._send(code, json.dumps(data).encode(), "application/json")

    def _send(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve_app():
    """Serve on any free port, tell the Mac app the address, and quit when it does."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)

    def quit_with_parent():
        sys.stdin.buffer.read()  # returns once the app is gone
        os._exit(0)

    threading.Thread(target=quit_with_parent, daemon=True).start()
    print(f"http://127.0.0.1:{server.server_address[1]}/", flush=True)
    server.serve_forever()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=8765)
    args.add_argument("--no-browser", action="store_true")
    args.add_argument("--app", action="store_true", help=argparse.SUPPRESS)  # started by YTracklist.app
    args = args.parse_args()
    if args.app:
        return serve_app()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        sys.exit(f"Port {args.port} is in use. YTracklist may already be open at http://127.0.0.1:{args.port}")
    url = f"http://127.0.0.1:{args.port}"
    print(f"YTracklist is running at {url}\nPress Ctrl-C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
