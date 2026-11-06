"""Talk to a router and turn `show ip ospf neighbor` into structured data."""
from __future__ import annotations

import socket

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoBaseException,
    NetmikoTimeoutException,
)
from ntc_templates.parse import parse_output
from paramiko.ssh_exception import SSHException

COMMAND = "show ip ospf neighbor"


class CollectionError(Exception):
    """A device could not be polled. `kind` says why (used in alerts)."""

    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


def _first_line(exc: Exception) -> str:
    """First NON-EMPTY line of an exception message (Netmiko messages often start with blank lines)."""
    for line in str(exc).splitlines():
        if line.strip():
            return line.strip()
    return type(exc).__name__


def tcp_port_open(host: str, port: int, timeout: float = 3.0) -> bool:
    """Used to tell 'device unreachable' apart from 'device reachable but SSH handshake failed'."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def parse_ospf_neighbors(raw: str, platform: str = "cisco_ios") -> list[dict]:
    """Raw CLI text -> list of dicts (via TextFSM / ntc-templates).

    Why not just `send_command(..., use_textfsm=True)`?
    Because TextFSM returns [] for text it doesn't recognise, so an error such as
    '% Invalid input detected' would look like "this router has zero neighbors"
    and trigger a FALSE critical alert. We guard against that explicitly.
    """
    text = raw.strip()
    if text.startswith("%") or "Invalid input" in text:
        raise CollectionError("bad_output", text.splitlines()[0])
    if not text:
        return []  # IOS prints nothing when there are no neighbors
    return parse_output(platform=platform, command=COMMAND, data=text)


def collect_ospf_neighbors(device: dict, username: str, password: str) -> list[dict]:
    """SSH to one device, run the command, return parsed neighbors."""
    params = {
        "device_type": device.get("device_type", "cisco_ios"),
        "host": device["host"],
        "username": username,
        "password": password,
        "port": device.get("port", 22),
        "conn_timeout": 10,   # TCP/SSH establishment
        "auth_timeout": 10,
        "read_timeout_override": 20,
    }
    try:
        with ConnectHandler(**params) as conn:
            raw = conn.send_command(COMMAND)
    except NetmikoAuthenticationException as exc:
        raise CollectionError("auth_failed", _first_line(exc)) from exc
    except (NetmikoTimeoutException, SSHException, EOFError) as exc:
        # Netmiko reports several different problems as "TCP connection failed".
        # If the port actually answers, the network is fine and the SSH handshake is the problem.
        if tcp_port_open(params["host"], params["port"]):
            raise CollectionError(
                "ssh_failed",
                "TCP port is open but the SSH session could not be established "
                "(old key exchange/cipher? slow device?) - run with --verbose, see README",
            ) from exc
        raise CollectionError("unreachable", _first_line(exc)) from exc
    except OSError as exc:  # connection refused, no route, etc.
        raise CollectionError("unreachable", str(exc)) from exc
    except NetmikoBaseException as exc:  # anything else Netmiko raises (read timeouts, ...)
        raise CollectionError("device_error", _first_line(exc)) from exc

    return parse_ospf_neighbors(raw, platform=params["device_type"])
