#!/usr/bin/env python3
"""Local web app for creating shaft insert STEP files."""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq

from shaft_insert import make_shaft_insert, shaft_insert_dimensions


PAGE = Path(__file__).resolve().parent / "shaft_insert.html"
HOST = "127.0.0.1"
PORT = 8766


def _model(data):
    return make_shaft_insert(
        outer_size=float(data["outer_size"]),
        outer_size_mode=data["outer_size_mode"],
        height=float(data["height"]),
        bore_shape=data["bore_shape"],
        bore_size=float(data["bore_size"]),
        bore_size_mode=data["bore_size_mode"],
        polygon_edges=int(data.get("polygon_edges", 6)),
        polygon_fit=data.get("polygon_fit", "inscribed"),
    )


class Handler(BaseHTTPRequestHandler):
    def _json(self, status, value):
        body = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in ("/", "/shaft_insert.html"):
            self.send_error(404)
            return
        content = PAGE.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if self.path not in ("/generate", "/dimensions"):
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 16_384:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(size))
            if self.path == "/dimensions":
                dims = shaft_insert_dimensions(
                    outer_size=float(data["outer_size"]),
                    outer_size_mode=data["outer_size_mode"],
                    height=float(data["height"]),
                    bore_shape=data["bore_shape"],
                    bore_size=float(data["bore_size"]),
                    bore_size_mode=data["bore_size_mode"],
                    polygon_edges=int(data.get("polygon_edges", 6)),
                    polygon_fit=data.get("polygon_fit", "inscribed"),
                )
                self._json(200, dims)
                return

            insert = _model(data)
            with TemporaryDirectory(prefix="shaft_insert_") as folder:
                path = Path(folder) / "shaft_insert.step"
                cq.exporters.export(insert, str(path), exportType="STEP")
                step_data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/step")
            self.send_header("Content-Disposition", 'attachment; filename="shaft_insert.step"')
            self.send_header("Content-Length", str(len(step_data)))
            self.end_headers()
            self.wfile.write(step_data)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:
            self._json(400, {"error": f"Could not create STEP file: {exc}"})

    def log_message(self, format_string, *args):
        print("[shaft insert] " + format_string % args)


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/"
    print(f"Shaft insert generator: {url}")
    print("Keep this window open while using the page. Press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
