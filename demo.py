"""Send real HTTP requests over loopback, with a temporary SQLite database."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import ProxyHandler, Request, build_opener

from crm import server


def post(url, event):
    request = Request(
        url,
        data=json.dumps(event).encode(),
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({})).open(request, timeout=5) as reply:
        return json.load(reply)


def run():
    initial = {
        "event_id": "evt-1",
        "lead_id": "lead-101",
        "version": 1,
        "service": "bot",
        "status": "new",
    }
    progress = dict(initial, event_id="evt-2", version=2, status="in_progress")
    won = dict(initial, event_id="evt-3", version=3, status="won")
    late = dict(progress, event_id="evt-4")
    with TemporaryDirectory() as work, server(Path(work) / "crm.sqlite") as app:
        worker = Thread(target=app.serve_forever)
        worker.start()
        try:
            url = f"http://127.0.0.1:{app.server_port}/webhooks/leads"
            return [
                post(url, event) for event in (initial, initial, progress, won, late)
            ]
        finally:
            app.shutdown()
            worker.join()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
