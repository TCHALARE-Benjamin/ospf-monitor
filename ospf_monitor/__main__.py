"""CLI entry point:  python -m ospf_monitor [--interval 30]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable

import yaml
from dotenv import find_dotenv, load_dotenv

from .alerts import notify
from .checker import Alert, check_device
from .collector import CollectionError, collect_ospf_neighbors

log = logging.getLogger("ospf_monitor")

CollectFn = Callable[[dict], list[dict]]


def run_check(devices: list[dict], expected: dict[str, list[str]],
              collect: CollectFn) -> tuple[dict, list[Alert]]:
    """Poll every device in parallel, return (snapshot, alerts).

    `collect` is injected so tests can fake the network.
    """
    def poll(dev: dict):
        try:
            return dev["name"], collect(dev), None
        except CollectionError as exc:
            return dev["name"], None, exc

    with ThreadPoolExecutor(max_workers=min(10, len(devices))) as pool:
        results = list(pool.map(poll, devices))

    snapshot: dict = {"timestamp": datetime.now().isoformat(timespec="seconds"), "devices": {}}
    alerts: list[Alert] = []

    for name, neighbors, error in results:
        if error:
            snapshot["devices"][name] = {"status": error.kind, "error": error.detail, "neighbors": []}
            alerts.append(Alert("CRITICAL", name, error.kind, "-",
                                f"{name}: cannot poll device ({error.kind}: {error.detail})"))
            continue
        snapshot["devices"][name] = {"status": "ok", "neighbors": neighbors}
        alerts.extend(check_device(name, neighbors, expected.get(name, [])))

    return snapshot, alerts


def save_snapshot(snapshot: dict, directory: Path = Path("snapshots")) -> Path:
    directory.mkdir(exist_ok=True)
    path = directory / f"ospf-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(snapshot, indent=2))
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monitor OSPF neighbors on lab routers")
    parser.add_argument("--inventory", default="inventory.yaml")
    parser.add_argument("--expected", default="expected_ospf.yaml")
    parser.add_argument("--interval", type=int, default=0,
                        help="seconds between checks; 0 = run once and exit")
    parser.add_argument("--verbose", action="store_true",
                        help="show low-level SSH library logs (use when debugging connections)")
    args = parser.parse_args(argv)

    load_dotenv(find_dotenv(usecwd=True))   # same folder as inventory.yaml
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s")
    if not args.verbose:  # paramiko prints full tracebacks for failures we already handle ourselves
        logging.getLogger("paramiko").setLevel(logging.CRITICAL)
    Path("logs").mkdir(exist_ok=True)
    logging.getLogger().addHandler(logging.FileHandler("logs/ospf_monitor.log"))

    username, password = os.getenv("NET_USERNAME"), os.getenv("NET_PASSWORD")
    if not username or not password:
        log.error("NET_USERNAME / NET_PASSWORD missing - copy .env.example to .env")
        return 1

    devices = yaml.safe_load(Path(args.inventory).read_text())["devices"]
    expected = yaml.safe_load(Path(args.expected).read_text())

    def collect(dev: dict) -> list[dict]:
        return collect_ospf_neighbors(dev, username, password)

    known: dict[tuple, Alert] = {}   # alerts already reported (loop mode)
    while True:
        snapshot, alerts = run_check(devices, expected, collect)
        path = save_snapshot(snapshot)

        current = {a.key: a for a in alerts}
        new = [a for k, a in current.items() if k not in known]
        recovered = [a for k, a in known.items() if k not in current]
        known = current

        if not alerts:
            log.info("All OSPF adjacencies healthy on %d devices (snapshot: %s)", len(devices), path)
        notify(new, recovered)

        if not args.interval:
            return 2 if alerts else 0
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
