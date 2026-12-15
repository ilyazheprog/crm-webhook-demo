**English** · [Русский](README.ru.md)

# From a website form to a CRM deal

[![CI](https://github.com/ilyazheprog/crm-webhook-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/ilyazheprog/crm-webhook-demo/actions/workflows/ci.yml)

What happens when a webhook arrives twice, or yesterday’s update arrives after a sale has closed? This small CRM accepts full lead snapshots over HTTP and uses SQLite to keep one deal per lead. You can also [try the browser demo](https://ilyazheprog.com/en/api-integration#demo).

## Run locally

Use Python 3.10+ with SQLite 3.24+ and the standard library. The sample data is synthetic. No API credentials, third-party packages or external servers are involved.

```sh
git clone https://github.com/ilyazheprog/crm-webhook-demo.git
cd crm-webhook-demo
python3 demo.py
python3 -m unittest -v
```

[demo.py](demo.py) starts an HTTP server on an available loopback port, sends five requests and prints their responses as JSON. It closes the server and removes the temporary database when finished.

| Delivery | Incoming version | Result | Stored status |
| --- | ---: | --- | --- |
| evt-1 | 1 | created | new |
| evt-1 again | 1 | duplicate | new |
| evt-2 | 2 | updated | in_progress |
| evt-3 | 3 | updated | won |
| evt-4 | 2 | stale | won |

## Send your own events

Run `python3 crm.py`. In another terminal, run this request twice.

```sh
curl -i http://127.0.0.1:8765/webhooks/leads \
  -H 'Content-Type: application/json' \
  -d '{"event_id":"evt-1","lead_id":"lead-101","version":1,"service":"bot","status":"new"}'
```

The first delivery creates a deal in demo.sqlite. The second returns duplicate. Now change event_id to evt-2, version to 2 and status to in_progress. After sending that update, retry the original request. The response still shows version 2. Manual runs share a persistent database. Use fresh event and lead IDs for a separate experiment.

## Three different keys

- **event_id** identifies a delivery and stays the same on retries. Reusing an event ID with a different payload yields HTTP 409.
- **lead_id** links all snapshots of a single inquiry. A customer can submit two distinct inquiries with the same phone number.
- **version** increases at the source. An older snapshot is ignored. A new event carrying the same version and content returns unchanged. A conflicting snapshot at the same version yields HTTP 409.

In [crm.py](crm.py), BEGIN IMMEDIATE starts the transaction before checking the event ID. The event and the deal commit together. A version conflict also rolls back the new event record. [Tests](test_crm.py) cover concurrent deliveries, restarts, invalid inputs, stale updates and rollback.

## Scope

Each event contains the full state. Applying this strategy to partial updates could lose changes from a missing version. A partial update stream needs a way to recover gaps.

The server models a CRM on localhost. Keep it off the public internet. A production integration needs sender verification, access controls, request limits, monitoring and retention rules. The [transactional outbox demo](https://github.com/ilyazheprog/telegram-outbox-demo) explores delivery retries on the sender side.

[MIT](LICENSE) · Ilya Zhenetskij
