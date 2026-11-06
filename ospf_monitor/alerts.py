"""Deliver alerts: always log locally, optionally push to a webhook (Slack/Discord/Teams)."""
from __future__ import annotations

import logging
import os

import requests

from .checker import Alert

log = logging.getLogger("ospf_monitor")


def notify(alerts: list[Alert], recovered: list[Alert] | None = None) -> None:
    lines = [f"[{a.severity}] {a.message}" for a in alerts]
    lines += [f"[RECOVERED] {a.message}" for a in (recovered or [])]
    if not lines:
        return

    for a in alerts:
        log.error("[%s] %s", a.severity, a.message)
    for a in recovered or []:
        log.info("[RECOVERED] %s", a.message)

    url = os.getenv("ALERT_WEBHOOK_URL")
    if url:
        try:
            # Slack and Teams accept "text"; Discord wants "content". Send both.
            body = "\n".join(lines)
            requests.post(url, json={"text": body, "content": body}, timeout=5).raise_for_status()
        except requests.RequestException as exc:
            log.warning("Webhook delivery failed: %s", exc)
