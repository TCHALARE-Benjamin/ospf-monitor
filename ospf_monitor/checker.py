"""Pure logic: compare ACTUAL state with EXPECTED state. No network, no I/O.

Keeping this free of side effects is what makes it easy to unit-test.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Alert:
    severity: str   # CRITICAL | WARNING
    device: str
    kind: str       # neighbor_missing | neighbor_not_full | unexpected_neighbor | unreachable ...
    subject: str    # e.g. the neighbor router-ID, or "-" for device-level alerts
    message: str

    @property
    def key(self) -> tuple[str, str, str]:
        """Identity of an alert, used to avoid re-sending the same one every cycle."""
        return (self.device, self.kind, self.subject)


def adjacency_state(raw_state: str) -> str:
    """'FULL/  -' or 'FULL/DR' -> 'FULL'."""
    return raw_state.split("/")[0].strip().upper()


def check_device(device: str, neighbors: list[dict], expected_ids: list[str]) -> list[Alert]:
    actual = {n["neighbor_id"]: n for n in neighbors}
    alerts: list[Alert] = []

    for rid in expected_ids:
        nbr = actual.get(rid)
        if nbr is None:
            alerts.append(Alert("CRITICAL", device, "neighbor_missing", rid,
                                f"{device}: OSPF neighbor {rid} is MISSING"))
        elif adjacency_state(nbr["state"]) != "FULL":
            alerts.append(Alert("WARNING", device, "neighbor_not_full", rid,
                                f"{device}: neighbor {rid} is in state "
                                f"{adjacency_state(nbr['state'])} on {nbr['interface']} (expected FULL)"))

    for rid, nbr in actual.items():
        if rid not in expected_ids:
            alerts.append(Alert("WARNING", device, "unexpected_neighbor", rid,
                                f"{device}: unexpected neighbor {rid} on {nbr['interface']}"))
    return alerts
