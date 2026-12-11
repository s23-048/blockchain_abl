"""
Lightweight HTTP Server for the Educational Paxos Consensus Simulator.

Uses only the Python standard library (zero external dependencies) for full
compatibility with macOS on Apple Silicon M4.
"""

import json
import os
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Tuple
from urllib.parse import urlparse

from bta_adapter import BAD_REQUEST, INTERNAL_SERVER_ERROR, OK, bta_response
from paxos_engine import PaxosNetwork

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class SimulatorApp:
    """Thread-safe container holding the live PaxosNetwork instance."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.network = PaxosNetwork()


def make_handler(app: SimulatorApp):
    class PaxosRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # Keep terminal output clean and readable during classroom demos
            pass

        def _send_json(self, http_status: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(http_status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Tuple[Dict[str, Any], bool]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length == 0:
                return {}, True
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                return (data if isinstance(data, dict) else {}), True
            except Exception:
                return {}, False

        def _serve_static(self, rel_path: str) -> None:
            target = (STATIC_DIR / rel_path).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            ext = target.suffix.lower()
            mime = MIME_TYPES.get(ext, "application/octet-stream")
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._serve_static("index.html")
                return
            if path.startswith("/static/"):
                self._serve_static(path[len("/static/") :])
                return
            if path == "/api/state":
                with app.lock:
                    state = app.network.get_state()
                self._send_json(HTTPStatus.OK, bta_response(OK, "State fetched", state))
                return
            if path == "/api/health":
                self._send_json(HTTPStatus.OK, bta_response(OK, "Paxos simulator healthy", {"status": "ok"}))
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            body, ok = self._read_json_body()
            if not ok:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    bta_response(BAD_REQUEST, "Invalid JSON request body"),
                )
                return

            try:
                with app.lock:
                    if path == "/api/propose":
                        value = str(body.get("value", "")).strip()
                        proposer_id = str(body.get("proposer_id", "proposer-1"))
                        explicit_num = body.get("proposal_number")
                        app.network.start_consensus(
                            value=value,
                            proposer_id=proposer_id,
                            explicit_proposal_number=explicit_num,
                        )
                        state = app.network.get_state()
                        self._send_json(HTTPStatus.OK, bta_response(OK, "Prepare phase started", state))
                        return

                    if path == "/api/step":
                        app.network.step_next()
                        state = app.network.get_state()
                        self._send_json(HTTPStatus.OK, bta_response(OK, "Advanced Paxos phase", state))
                        return

                    if path == "/api/auto-run":
                        value = body.get("value")
                        app.network.auto_run(value=str(value) if value is not None else None)
                        state = app.network.get_state()
                        self._send_json(HTTPStatus.OK, bta_response(OK, "Auto run finished", state))
                        return

                    if path == "/api/reset":
                        app.network.reset()
                        state = app.network.get_state()
                        self._send_json(HTTPStatus.OK, bta_response(OK, "Simulation reset", state))
                        return

                    if path == "/api/node/toggle":
                        node_id = str(body.get("node_id", ""))
                        if "online" in body:
                            online = bool(body["online"])
                        else:
                            current = app.network.get_acceptor(node_id).online
                            online = not current
                        app.network.set_node_online(node_id, online)
                        state = app.network.get_state()
                        self._send_json(HTTPStatus.OK, bta_response(OK, "Node state updated", state))
                        return

                    if path == "/api/scenario":
                        scenario_id = int(body.get("scenario_id", 0))
                        custom_val = body.get("value")
                        app.network.run_scenario(
                            scenario_id,
                            custom_value=str(custom_val) if custom_val else None,
                        )
                        state = app.network.get_state()
                        self._send_json(
                            HTTPStatus.OK,
                            bta_response(OK, f"Executed scenario {scenario_id}", state),
                        )
                        return

                self.send_error(HTTPStatus.NOT_FOUND, "API endpoint not found")
            except (ValueError, KeyError) as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    bta_response(BAD_REQUEST, str(exc), app.network.get_state()),
                )
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    bta_response(INTERNAL_SERVER_ERROR, f"Internal error: {exc}"),
                )

    return PaxosRequestHandler


def run_server(host: str = "127.0.0.1", port: int = 8080) -> None:
    app = SimulatorApp()
    server = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"Paxos Educational Blockchain Simulator running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    env_port = int(os.environ.get("PORT", "8080"))
    run_server(port=env_port)
