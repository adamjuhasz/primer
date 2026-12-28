"""Bounded live evaluation only. Every attempted request has a durable receipt."""
from decimal import Decimal
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
from threading import Event
import time

MODEL = "deepseek/deepseek-v4.1-flash-1214"
ROUTE = MODEL + ":exacto"
RESERVE = Decimal("0.04")
LIMIT = 40_000


def paid_body(content, judging=False):
    # Eval-only ceilings. Allow 40k input bytes + chat overhead at $0.50/M
    # and up to 4096 completion tokens including reasoning at $2/M.
    if set(content) != {"messages", "response_format"}:
        raise ValueError("Expected a structured text request")
    return dict(model=ROUTE, temperature=0.2 if judging else 0.9, max_tokens=4096,
                reasoning=dict(effort="low", exclude=True),
                provider=dict(data_collection="deny", require_parameters=True,
                              max_price=dict(prompt=0.5, completion=2, request=0)),
                **content)


def api_key():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not re.fullmatch(r"sk-or-[A-Za-z0-9_-]+", key):
        raise ValueError("Set OPENROUTER_API_KEY for a live run")
    return key


def post(body):
    key = api_key()
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=90)
    try:
        conn.request("POST", "/api/v1/chat/completions", body,
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        data = response.read(131073)
        if len(data) > 131072 or key.encode() in data:
            raise ValueError("invalid envelope")
        return json.loads(data)
    finally:
        conn.close()


def write(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2, allow_nan=False)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Ledger:
    def __init__(self, directory, budget, send=post):
        self.path = Path(directory)
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.budget = Decimal(str(budget))
        if not self.budget.is_finite() or not RESERVE <= self.budget <= 20:
            raise ValueError("Budget must be $0.04 to $20")
        self.send = send
        self.stopped = Event()

    def records(self):
        return [json.loads(p.read_text()) for p in sorted(self.path.glob("call-*.json"))]

    def call(self, name, body, *, cached_only=False):
        if not re.fullmatch(r"[a-z0-9_-]{1,120}", name):
            raise ValueError("Bad call ID")
        raw = json.dumps(body, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        if len(raw) > LIMIT or b"sk-or-" in raw:
            raise ValueError("Unsafe or oversized request")
        path = self.path / f"call-{name}.json"
        sha = hashlib.sha256(raw).hexdigest()
        with (self.path / "budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                row = json.loads(path.read_text())
                if row["sha"] != sha:
                    raise ValueError("Changed input. Choose a fresh variant name or run.")
                if "output" not in row:
                    raise RuntimeError("Unresolved call already reserved")
                return row
            if cached_only:
                raise FileNotFoundError(name)
            if self.stopped.is_set():
                raise RuntimeError("Dispatch stopped after a failed request")
            rows = self.records()
            # Replace a reservation only with a confirmed charge. In-flight and
            # uncertain requests keep their full reservation across restarts.
            charges = [Decimal(r.get("cost", r["reserved"])) for r in rows]
            if any(not 0 <= value <= RESERVE for value in charges) or sum(charges) + RESERVE > self.budget:
                raise RuntimeError("Budget exhausted")
            row = dict(id=name, sha=sha, request=body, reserved=str(RESERVE))
            write(path, row)
        started = time.monotonic()
        try:
            reply = self.send(raw)
            row["seconds"] = round(time.monotonic() - started, 3)
            usage = reply["usage"]
            cost = Decimal(str(usage["cost"]))
            if not cost.is_finite() or cost < 0 or usage.get("is_byok"):
                raise ValueError("Unusable usage")
            row.update(cost=str(cost), provider=str(reply.get("provider", ""))[:96],
                       model=reply["model"], tokens=usage.get("completion_tokens"))
            if cost > RESERVE or reply["model"] not in (MODEL, ROUTE):
                raise ValueError("Unexpected model or cost")
            choice, = reply["choices"]
            if (reply.get("error") is not None or choice.get("error") is not None
                    or choice["finish_reason"] != "stop" or choice["message"].get("refusal")):
                raise ValueError("Incomplete response")
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty response")
            row["output"] = content
        except Exception as exc:
            self.stopped.set()
            row["error"] = type(exc).__name__
            write(path, row)
            raise
        write(path, row)
        return row
