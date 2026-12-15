"""Small, local-only website-to-CRM integration using versioned snapshots."""

import json
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Conflict(ValueError):
    """The sender reused an identifier with different data."""


def initialise(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS deals (
                lead_id TEXT PRIMARY KEY, version INTEGER NOT NULL,
                service TEXT NOT NULL, status TEXT NOT NULL
            );
        """)


def validate(event):
    fields = {"event_id", "lead_id", "version", "service", "status"}
    if not isinstance(event, dict) or set(event) != fields:
        raise ValueError("Expected one full lead snapshot")
    for key in ("lead_id", "event_id"):
        if not isinstance(event[key], str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,64}", event[key]
        ):
            raise ValueError("Invalid identifier")
    if type(event["version"]) is not int or not 1 <= event["version"] <= 2**63 - 1:
        raise ValueError("Expected a positive integer version")
    if event["service"] not in ("bot", "crm", "mini-app") or event["status"] not in (
        "new",
        "in_progress",
        "won",
    ):
        raise ValueError("Unknown service or status")


def receive(path, event):
    """Apply one snapshot and record its event atomically, even with multiple writers."""
    validate(event)
    payload = json.dumps(event, sort_keys=True)
    lead, version = event["lead_id"], event["version"]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        seen = db.execute(
            "SELECT payload FROM events WHERE event_id=?", (event["event_id"],)
        ).fetchone()
        current = db.execute(
            "SELECT version, service, status FROM deals WHERE lead_id=?", (lead,)
        ).fetchone()
        if seen and seen[0] != payload:
            raise Conflict("event_id already used for a different payload")
        if not seen:
            db.execute("INSERT INTO events VALUES (?,?)", (event["event_id"], payload))
        if seen:
            outcome = "duplicate"
        elif current and version < current[0]:
            outcome = "stale"
        elif current and version == current[0]:
            if current[1:] != (event["service"], event["status"]):
                raise Conflict("Conflicting snapshots at the same version")
            outcome = "unchanged"
        else:
            db.execute(
                """
                INSERT INTO deals VALUES (?,?,?,?)
                ON CONFLICT(lead_id) DO UPDATE SET
                    version=excluded.version, service=excluded.service, status=excluded.status
            """,
                (lead, version, event["service"], event["status"]),
            )
            outcome = "updated" if current else "created"
            current = (version, event["service"], event["status"])
        return {
            "result": outcome,
            "lead_id": lead,
            "version": current[0],
            "service": current[1],
            "status": current[2],
        }


class CRMServer(HTTPServer):
    database: Path


class Handler(BaseHTTPRequestHandler):
    server: CRMServer

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/webhooks/leads":
            return self.reply(404, {"error": "Unknown route"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Expected application/json"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.reply(413, {"error": "Expected a 1–4096 byte snapshot"})
            event = json.loads(self.rfile.read(size).decode("utf-8"))
            result = receive(self.server.database, event)
        except Conflict as exc:
            return self.reply(409, {"error": str(exc)})
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Invalid JSON or snapshot"})
        except sqlite3.Error:
            return self.reply(503, {"error": "Storage unavailable"})
        self.reply(200, result)


def server(path: Path, port: int = 0) -> CRMServer:
    initialise(path)
    http = CRMServer(("127.0.0.1", port), Handler)
    http.database = path
    return http


if __name__ == "__main__":
    with server(Path("demo.sqlite"), 8765) as app:
        print("Local CRM demo on http://127.0.0.1:8765/webhooks/leads")
        app.serve_forever()
