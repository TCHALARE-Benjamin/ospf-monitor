# OSPF Neighbor Monitor

[![tests](https://github.com/Bentchala/ospf-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/Bentchala/ospf-monitor/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

**A Python tool that logs into routers over SSH in parallel, turns `show ip ospf neighbor` into structured JSON,
compares it with a declared "intended state", and alerts when the network drifts
(log file, webhook, and a CI-friendly exit code).**

Built and tested on a 3-router OSPF lab in GNS3. This is **Stage 1** of a path from CLI-driven operations
to model-driven network automation (see [Roadmap](#roadmap)).

## The problem

Router CLI output is written for humans. A script cannot reliably reason about a wall of text, and checking
neighbors by hand on every router does not scale. This project treats the network as data: collect, parse into
dictionaries, compare with the intended state, and report only what deviates.

## What this project demonstrates

| Area | Evidence in this repo |
|---|---|
| **Networking** | OSPF area 0 with point-to-point links, explicit router-IDs, management plane kept out of OSPF, GNS3 lab with a Cloud/TAP bridge to the host |
| **Network automation** | Netmiko (SSH), TextFSM via ntc-templates, JSON snapshots, intent-based verification (`expected_ospf.yaml`) |
| **Python engineering** | Pure logic separated from I/O, dependency injection for testing, `ThreadPoolExecutor`, dataclasses, `argparse` CLI |
| **Reliability** | Distinct failure types (`unreachable`, `ssh_failed`, `auth_failed`, `bad_output`, `neighbor_*`), alert de-duplication with recovery messages, guard against silent parse failures |
| **Quality and delivery** | 10 pytest tests on real IOS output fixtures, GitHub Actions CI, secrets in `.env`, pinned dependency with documented reason |
| **Troubleshooting** | Written root-cause notes in [docs/design-decisions.md](docs/design-decisions.md), including a legacy SSH key-exchange incompatibility |

## The lab

![Lab topology](docs/images/topology.svg)

Full addressing table, GNS3 management-network setup and ready-to-paste router configs:
[docs/lab-setup.md](docs/lab-setup.md) and [`lab/`](lab/).

## How it works

```
inventory.yaml ─┐
                ├─> collector ──> parsed dicts ──> checker ──> alerts ──┬─> console + logs/ospf_monitor.log
expected_ospf.yaml ┘ (Netmiko +      (JSON snapshot    (pure          ├─> webhook (Slack / Discord / Teams)
                      TextFSM)         saved to disk)    logic)        └─> exit code 0 = healthy, 2 = alerts
```

| Module | Role |
|---|---|
| `ospf_monitor/collector.py` | The only code that touches the network: SSH, parsing, error classification |
| `ospf_monitor/checker.py` | Pure comparison of actual vs expected state (no I/O, fully unit-tested) |
| `ospf_monitor/alerts.py` | Local logging plus optional webhook |
| `ospf_monitor/__main__.py` | Orchestration: threads, snapshots, alert de-duplication, exit codes |

### Example output

_Illustrative format of the tool's output; real captures from the lab are in [docs/test-evidence.md](docs/test-evidence.md)._

Healthy network:

```text
INFO     All OSPF adjacencies healthy on 3 devices (snapshot: snapshots/ospf-20261022-203001.json)
```

After `shutdown` on R1 `Gi0/1` (R2 notices once its dead timer expires), then `no shutdown`:

```text
ERROR    [CRITICAL] R1: OSPF neighbor 2.2.2.2 is MISSING
ERROR    [CRITICAL] R2: OSPF neighbor 1.1.1.1 is MISSING
INFO     [RECOVERED] R1: OSPF neighbor 2.2.2.2 is MISSING
INFO     [RECOVERED] R2: OSPF neighbor 1.1.1.1 is MISSING
```

Each run also stores the parsed data (`snapshots/ospf-<timestamp>.json`):

```json
{
  "R1": {
    "status": "ok",
    "neighbors": [
      {
        "neighbor_id": "3.3.3.3",
        "state": "FULL/  -",
        "ip_address": "10.0.13.3",
        "interface": "GigabitEthernet0/2"
      }
    ]
  }
}
```

## Quick start

Requirements: Python 3.11+, and either the GNS3 lab from [docs/lab-setup.md](docs/lab-setup.md) or any Cisco IOS devices reachable over SSH.

```bash
git clone https://github.com/Bentchala/ospf-monitor.git && cd ospf-monitor
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # set NET_USERNAME / NET_PASSWORD
pytest -q                         # 10 tests, no lab needed
python -m ospf_monitor            # one check; exit code 0 = healthy, 2 = alerts
python -m ospf_monitor --interval 30   # continuous monitoring
python -m ospf_monitor --verbose       # low-level SSH logs for debugging
```

Edit `inventory.yaml` (which devices) and `expected_ospf.yaml` (which neighbors each router should have).

## How it was verified

* **Unit tests** run the parser and checker against real `show ip ospf neighbor` output fixtures, with the network replaced by a fake. CI runs them on Python 3.11, 3.12 and 3.13 for every push.
* **Failure drills** in the live lab (link down, router off, wrong password, stuck adjacency, undeclared neighbor) with the observed output: [docs/test-evidence.md](docs/test-evidence.md).

## Design decisions and problems solved

Full write-up: [docs/design-decisions.md](docs/design-decisions.md). Highlights:

* **Intent vs reality.** The tool reports drift from a declared state, the same idea used by later stages (templates, NETCONF, CI/CD).
* **Neighbors are identified by router-ID**, not IP or interface, so renumbering does not break the check.
* **Silent-failure guard.** TextFSM returns an empty list for text it does not recognise, so a CLI error would look like "zero neighbors" and cause a false critical alert. The parser rejects `%` errors explicitly.
* **Accurate failure types.** Netmiko reports several problems as "TCP connection failed". The collector probes the port to separate "device unreachable" from "reachable but SSH handshake failed".
* **Legacy SSH.** Old IOS only offers SHA-1 key exchange, which paramiko 5 removed. The dependency is pinned (`paramiko<5`) and the trade-off is documented.

## Limitations

* Targets Cisco IOS output (`cisco_ios`); other platforms need the matching ntc-templates platform and testing.
* One shared credential pair for all devices; no vault integration.
* Polling, not event-driven. Streaming telemetry would be the production alternative.
* The `paramiko<5` pin is a lab trade-off for legacy images, not a production recommendation.

## Roadmap

1. **Stage 1 (this repo):** CLI to structured data with Netmiko and TextFSM.
2. **Stage 2:** generate configs from templates and data (Jinja2 + YAML), push and validate them.
3. **Stage 3:** model-driven interfaces (RESTCONF / NETCONF with YANG), where TextFSM is no longer needed.
4. **Stage 4:** orchestration and pipeline (Nornir or similar, plus CI deployment checks).

## License

MIT, see [LICENSE](LICENSE).
