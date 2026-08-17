#!/usr/bin/env python3
"""Standard-library HTTP server for one immutable frozen PI0.5 runtime."""

from __future__ import annotations

import argparse
import json
import os
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from c3g_policy_service import ContractError, FrozenPI05Runtime, load_contract_identity


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    args = parser.parse_args()
    config = load_json(args.config.resolve())
    identity = load_contract_identity(args.identity.resolve())
    runtime = FrozenPI05Runtime(config, identity)

    class Handler(BaseHTTPRequestHandler):
        server_version = "C3GFrozenPI05/1.0"

        def log_message(self, fmt: str, *values: object) -> None:
            print(f"http client={self.client_address[0]} {fmt % values}", flush=True)

        def send_json(self, status: int, value: Any) -> None:
            body = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "status": "healthy",
                        "policy_protocol_version": identity["policy_protocol_version"],
                        "policy_loaded": runtime.loaded,
                        "service_started_by_c3g": False,
                        "pid": os.getpid(),
                    },
                )
            elif self.path == "/identity":
                self.send_json(HTTPStatus.OK, identity)
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "unknown endpoint"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/actions":
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "unknown endpoint"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > int(config["max_request_bytes"]):
                    raise ContractError("invalid request body length")
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ContractError("request body must be a JSON object")
                self.send_json(HTTPStatus.OK, runtime.infer(payload))
            except (ContractError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
                self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
            except Exception as exc:  # fail closed and preserve server log evidence
                traceback.print_exc()
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"inference failed: {type(exc).__name__}: {exc}"},
                )

    address = (str(config["bind_address"]), int(config["port"]))
    server = ThreadingHTTPServer(address, Handler)
    print(
        json.dumps(
            {
                "event": "POLICY_SERVICE_READY",
                "bind_address": address[0],
                "port": address[1],
                "pid": os.getpid(),
                "device": config["device"],
                "identity": identity,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

