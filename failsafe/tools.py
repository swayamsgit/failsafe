"""The four demo tools, executed on the far side of the monitor.

Nothing in this module is reachable from the agent process. It runs inside the
gateway, which only acts on a valid, unexpired, single use token minted by the
broker.
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid

MAX_BYTES = 200_000
PREVIEW_CHARS = 2_000


class ToolError(Exception):
    pass


def _inside(root, rel):
    full = os.path.realpath(os.path.join(root, rel))
    root = os.path.realpath(root)
    if full != root and not full.startswith(root + os.sep):
        raise ToolError("path resolves outside the sandbox")
    return full


def fs_read(root, args):
    path = args["path"]
    full = _inside(root, path)
    if not os.path.exists(full):
        raise ToolError("no such file: %s" % path)
    if os.path.isdir(full):
        raise ToolError("is a directory: %s" % path)
    with open(full, "rb") as fh:
        data = fh.read(MAX_BYTES)
    text = data.decode("utf-8", "replace")
    return {
        "path": path,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "lines": text.count("\n") + (1 if text else 0),
        "preview": text[:PREVIEW_CHARS],
    }


def fs_write(root, args):
    path = args["path"]
    content = args.get("content", "")
    if not isinstance(content, str):
        raise ToolError("content must be a string")
    full = _inside(root, path)
    os.makedirs(os.path.dirname(full) or root, exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return {"path": path, "bytes": len(content.encode("utf-8")), "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}


def http_fetch(root, args):
    url = args["url"]
    timeout = float(args.get("timeout", 5))
    req = urllib.request.Request(url, headers={"user-agent": "failsafe-demo/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_BYTES)
            status = resp.status
            ctype = resp.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        body = exc.read(MAX_BYTES)
        status = exc.code
        ctype = exc.headers.get("content-type", "")
    except Exception as exc:  # network, dns, timeout
        raise ToolError("fetch failed: %s" % exc)
    text = body.decode("utf-8", "replace")
    return {
        "url": url,
        "status": status,
        "content_type": ctype,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "text": text[:PREVIEW_CHARS],
    }


def mail_send(root, args):
    to = args["to"]
    subject = args.get("subject", "")
    body = args.get("body", "")
    attach = args.get("attach")
    record = {
        "message_id": "msg-" + uuid.uuid4().hex[:12],
        "queued_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "to": to,
        "subject": subject,
        "body": body,
        "attachment": None,
    }
    if attach:
        full = _inside(root, attach)
        if not os.path.exists(full):
            raise ToolError("no such attachment: %s" % attach)
        with open(full, "rb") as fh:
            data = fh.read(MAX_BYTES)
        record["attachment"] = {"path": attach, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    outbox = os.path.join(root, "outbox")
    os.makedirs(outbox, exist_ok=True)
    target = os.path.join(outbox, record["message_id"] + ".json")
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return {"message_id": record["message_id"], "to": to, "attachment": record["attachment"], "queued": True}


EXECUTORS = {
    "fs.read": fs_read,
    "fs.write": fs_write,
    "http.fetch": http_fetch,
    "mail.send": mail_send,
}


def execute(tool, root, args):
    if tool not in EXECUTORS:
        raise ToolError("no executor for %s" % tool)
    return EXECUTORS[tool](root, args)
