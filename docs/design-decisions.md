# Design decisions and problems solved

## Design decisions

1. **Intent vs reality.** `expected_ospf.yaml` declares what the network should look like; the tool only reports
   drift. The same pattern underlies template-based configuration and CI/CD for networks.
2. **Neighbors are identified by router-ID.** IP addresses and interface names change; router-IDs are stable.
3. **Pure checker.** `checker.py` has no I/O, so the decision logic is trivial to unit-test with fixtures.
4. **Injected collector.** `run_check()` receives the collection function as an argument, so tests replace the
   network with a fake and still exercise threading, snapshots and alert creation.
5. **Distinct failure modes.** "Router unreachable", "SSH handshake failed", "bad credentials" and "neighbor
   missing" are different incidents with different fixes. A naive script reports all of them as "neighbor missing".
6. **Alert de-duplication.** In `--interval` mode an alert is sent once when it appears and once on recovery.
7. **Secrets in `.env`**, never in code or Git; `.env.example` documents the variables.
8. **Parallel polling.** One thread per device keeps a check as fast as the slowest router, not the sum of all.

## Problems encountered and how they were solved

### 1. A CLI error looked like "no neighbors"

* **Symptom:** found by probing the parser with unrecognised text: it returned `[]` instead of failing.
* **Cause:** TextFSM/ntc-templates returns an empty list instead of raising when the text does not match the template.
  A message such as `% Invalid input detected` would therefore be read as "this router has zero neighbors"
  and trigger a false critical alert.
* **Fix:** `parse_ospf_neighbors()` rejects output starting with `%` and raises a `bad_output` error; empty output is
  treated as "no neighbors" (which is what IOS prints). Covered by unit tests.
* **Lesson:** a parser that never fails is dangerous; validate before trusting.

### 2. `Incompatible ssh peer (no acceptable kex algorithm)`

* **Symptom:** every connection to the lab router failed although ping and TCP port 22 worked.
* **Cause:** the router (SSH banner `Cisco-1.25`) offers only SHA-1 based key-exchange algorithms. Paramiko 5.x, the SSH
  library used by Netmiko, removed all SHA-1 key exchanges. Paramiko 4.x still supports them.
* **Reproduction:** a local fake SSH server restricted to `diffie-hellman-group1-sha1` reproduced the exact error with
  paramiko 5.1 and connected successfully with paramiko 4.0.
* **Fix:** `requirements.txt` pins `paramiko>=3.4,<5`, with a comment explaining why.
* **Trade-off:** acceptable for an isolated lab; in production, upgrade the device software and remove the pin.

### 3. Misleading error message from Netmiko

* **Symptom:** the alert said "unreachable: TCP connection to device failed" while the TCP port was open.
* **Cause:** Netmiko raises the same timeout exception for several different failures, including a failed SSH handshake.
* **Fix:** the collector probes the TCP port when that exception occurs. Port closed means `unreachable`; port open
  means `ssh_failed` with a hint to run `--verbose`. Netmiko messages that start with blank lines are also handled
  (first non-empty line is reported).
* **Lesson:** classify errors by what you can verify, not by the exception name alone.

### 4. `pytest` could not import the package

* **Symptom:** `ModuleNotFoundError: No module named 'ospf_monitor'` with `pytest -q` (but not with `python -m pytest`).
* **Cause:** plain `pytest` does not add the project root to `sys.path`.
* **Fix:** `pytest.ini` with `pythonpath = .`. Verified by removing and restoring the file.
