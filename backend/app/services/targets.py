"""Writes Prometheus file_sd targets so registering an app in CloudPulse makes Prometheus scrape it."""
import json
import os
from urllib.parse import urlparse


def host_port(base_url: str) -> str:
    u = urlparse(base_url)
    port = u.port or (443 if u.scheme == "https" else 80)
    return f"{u.hostname}:{port}"


def sync_targets(apps, path: str | None) -> None:
    if not path:
        return
    payload = [{"targets": [host_port(a.base_url)], "labels": {"service": a.service_name}} for a in apps]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, path)  # atomic so Prometheus never reads a half-written file
