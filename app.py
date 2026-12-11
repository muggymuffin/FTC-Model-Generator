#!/usr/bin/env python3
"""Local no-build web interface for the flex wheel STEP generator."""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from flex_wheel import make_flex_wheel
import cadquery as cq


ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "index.html"
HOST = "127.0.0.1"
PORT = 8765


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        content = PAGE.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if self.path != "/generate":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > 16_384:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(size))
            wheel = make_flex_wheel(
                outer_radius=float(data["outer_radius"]),
                hub_radius=float(data["hub_radius"]),
                spoke_count=int(data["spoke_count"]),
                wheel_height=float(data["wheel_height"]),
                outer_wall_thickness=float(data["outer_wall_thickness"]),
                spoke_thickness=float(data["spoke_thickness"]),
                hub_hole_wall_thickness=float(data["hub_hole_wall_thickness"]),
                spoke_v_angle_degrees=float(data["spoke_angle"]),
                spoke_v_position_percent=float(data["spoke_v_position"]),
            )
            with TemporaryDirectory(prefix="flex_wheel_") as folder:
                path = Path(folder) / "flex_wheel.step"
                cq.exporters.export(wheel, str(path), exportType="STEP")
                step_data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/step")
            self.send_header("Content-Disposition", 'attachment; filename="flex_wheel.step"')
            self.send_header("Content-Length", str(len(step_data)))
            self.end_headers()
            self.wfile.write(step_data)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            self._send_error(str(exc))
        except Exception as exc:
            self._send_error(f"Could not create STEP file: {exc}")

    def _send_error(self, message):
        body = json.dumps({"error": message}).encode("utf-8")
        self.send_response(400)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        print("[flex wheel] " + format_string % args)


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/"
    print(f"Flex wheel generator: {url}")
    print("Keep this window open while using the page. Press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    HTTPServer((HOST, PORT), Handler).serve_forever()
