"""Loopback JSON services for the SDK-independent cloud clients.

Preserve HTTP method, bearer authentication, URL, body, status and response
envelopes. The local store implements only document and newsletter operations
used in these tests. No remote delivery, rate limits or account provisioning.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import count
from threading import Thread
from urllib.parse import unquote, urlsplit


@contextmanager
def serve(api):
    """Give the real requests sessions an ephemeral loopback endpoint."""

    class Handler(BaseHTTPRequestHandler):
        def handle_api(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length)) if length else {}
            path = unquote(urlsplit(self.path).path)
            if self.headers.get("Authorization") != f"Bearer {api.token}":
                status, payload = 401, {"message": "Unauthorized"}
            else:
                try:
                    status, payload = api.dispatch(self.command, path, body)
                except KeyError:
                    status, payload = 404, {"message": "Missing resource"}
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = handle_api

        def log_message(self, format, *args):
            """Keep local request details out of pytest output."""

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


class FakeCoda:
    """Persist documents by ID and expose the Coda document response fields."""

    def __init__(self):
        self.token = "local-coda"
        self.docs = {}
        self.ids = count(1)

    def dispatch(self, method, path, body):
        if path == "/docs":
            if method == "GET":
                return 200, {"items": list(self.docs.values())}
            if method == "POST":
                doc_id = f"doc-{next(self.ids)}"
                doc = {
                    "id": doc_id,
                    "type": "doc",
                    "name": body["title"],
                    "browserLink": f"/d/{doc_id}",
                    "href": f"/docs/{doc_id}",
                    "createdAt": "2023-01-01T12:00:00Z",
                }
                self.docs[doc_id] = doc
                return 201, doc
        if path.startswith("/docs/"):
            doc_id = path.removeprefix("/docs/")
            if method == "GET":
                return 200, self.docs[doc_id]
            if method == "DELETE":
                del self.docs[doc_id]
                return 202, {}
        raise KeyError(path)


class FakeNewsletter:
    """Maintain lists, contacts, campaign state and import task counts."""

    def __init__(self):
        self.token = "local-newsletter"
        self.newsletter_id = "nl-123"
        self.credits = 50
        self.ids = count(1)
        self.collections = {
            k: {} for k in ("campaigns", "mailing-lists", "contacts", "tasks")
        }
        self.members = {}
        self.envelope = True
        self.list_key = None

    def _page(self, rows):
        return {self.list_key: rows} if self.list_key else rows

    def dispatch(self, method, path, body):
        prefix = f"/1/newsletters/{self.newsletter_id}/"
        if not path.startswith(prefix):
            raise KeyError(path)
        parts = path.removeprefix(prefix).split("/")
        result = self._resource(method, parts, body)
        if self.envelope:
            return 200, {"data": result}
        return 200, result

    def _resource(self, method, parts, body):
        if parts == ["credits"] and method == "GET":
            return {"remaining": self.credits}
        kind, *tail = parts
        collection = self.collections[kind]
        if not tail:
            if method == "GET":
                return self._page(list(collection.values()))
            if method == "POST":
                item_id = str(next(self.ids))
                collection[item_id] = {**body, "id": item_id}
                if kind == "mailing-lists":
                    self.members[item_id] = set()
                return collection[item_id]
            raise KeyError(method)
        item_id, *action = tail
        item = collection[item_id]
        if not action:
            if method == "GET":
                return item
            if method == "PUT":
                item.update(body)
                return item
            if method == "DELETE":
                del collection[item_id]
                if kind == "contacts":
                    for members in self.members.values():
                        members.discard(item_id)
                return {}
        if kind == "campaigns":
            if method == "GET" and action == ["statistics"]:
                return {"sent": item.get("sent", 0)}
            if method == "POST":
                return self._campaign(item, action, body)
        if kind == "mailing-lists" and action[0] == "contacts":
            return self._contacts(item_id, method, action[1:], body)
        raise KeyError(parts)

    def _campaign(self, item, action, body):
        if action == ["test"]:
            item["test_email"] = body["email"]
        elif action == ["schedule"]:
            item["send_at"] = body["send_at"]
        elif action == ["unschedule"]:
            del item["send_at"]
        elif action == ["send"]:
            recipients = len(self.members[item["mailing_list_id"]])
            item["sent"] = item.get("sent", 0) + recipients
            self.credits -= recipients
        else:
            raise KeyError(action)
        return item

    def _contacts(self, list_id, method, action, body):
        contacts = self.collections["contacts"]
        members = self.members[list_id]
        if not action and method == "GET":
            return self._page([contacts[key] for key in sorted(members)])
        if method == "POST" and action == ["import"]:
            for contact in body["contacts"]:
                key = str(next(self.ids))
                contacts[key] = {**contact, "id": key}
                members.add(key)
            task_id = str(next(self.ids))
            self.collections["tasks"][task_id] = {"imported": len(body["contacts"])}
            return {"task_id": task_id}
        if method == "POST" and len(action) == 2:
            key, verb = action
            contact = contacts[key]
            if verb == "subscribe":
                members.add(key)
            elif verb == "unsubscribe":
                members.remove(key)
            else:
                raise KeyError(verb)
            return contact
        raise KeyError(action)
