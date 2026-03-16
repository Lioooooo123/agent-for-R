#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from urllib import request


def http_json(url: str, *, method: str = "GET", payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=headers, method=method)
    with request.urlopen(req) as resp:
        return json.load(resp)


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test the Stats-R Agent API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--query",
        default="请使用 mtcars 做一个回归分析，并解释为什么选这个方法。",
    )
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    session = http_json(f"{args.base_url}/v1/sessions", method="POST")
    task = http_json(
        f"{args.base_url}/v1/sessions/{session['session_id']}/messages",
        method="POST",
        payload={"content": args.query, "file_refs": []},
    )

    deadline = time.time() + args.timeout
    last = {}
    while time.time() < deadline:
        last = http_json(f"{args.base_url}/v1/tasks/{task['task_id']}")
        if last["status"] not in {"queued", "running"}:
            break
        time.sleep(0.2)

    print(
        json.dumps(
            {
                "status": last.get("status"),
                "answer_preview": (last.get("answer") or "")[:300],
                "tables": [
                    item["name"]
                    for item in last.get("state", {})
                    .get("execution_result", {})
                    .get("tables", [])
                ],
                "stdout_preview": (
                    last.get("state", {}).get("execution_result", {}).get("stdout", "")[:200]
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    return 0 if last.get("status") == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
