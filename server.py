"""Web server for log statistics.

Provides a /stats endpoint that returns:
- total: total number of log entries
- by_level: breakdown by log level (INFO/WARN/ERROR based on HTTP status)
"""

from __future__ import annotations

import json
import os
import sys

from flask import Flask, jsonify

from parser import parse_line

app = Flask(__name__)

LOG_DIR = os.environ.get("LOG_DIR", "logs")


def parse_logs(directory: str) -> list[dict]:
    """Read all .jsonl files in a directory and parse each line."""
    entries = []
    if not os.path.isdir(directory):
        return entries
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".jsonl"):
            continue
        path = os.path.join(directory, filename)
        with open(path) as f:
            for line in f:
                entry = parse_line(line)
                if entry is not None:
                    entries.append(entry)
    return entries


def get_log_level(status: int) -> str:
    """Map HTTP status code to log level."""
    if 200 <= status < 400:
        return "INFO"
    elif 400 <= status < 500:
        return "WARN"
    else:
        return "ERROR"


@app.route("/stats")
def stats():
    """Return statistics about log entries."""
    entries = parse_logs(LOG_DIR)

    total = len(entries)
    by_level = {"INFO": 0, "WARN": 0, "ERROR": 0}

    for entry in entries:
        status = entry.get("status", 200)
        level = get_log_level(status)
        by_level[level] += 1

    return jsonify({
        "total": total,
        "by_level": by_level
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
