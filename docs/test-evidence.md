# Test evidence

Two layers of verification:

1. **Automated:** `pytest -q` runs 10 tests on real IOS output fixtures with a fake network. CI runs them on every push
   (see the badge in the README).
2. **Live lab drills:** the monitor runs with `python -m ospf_monitor --interval 10` while the lab is deliberately broken.

For every drill, paste the real terminal output into the block. Delete any drill you did not run.

| # | Action | Expected alert |
|---|---|---|
| 1 | `shutdown` on R1 Gi0/1 | CRITICAL `neighbor_missing` on R1 and R2 (R2 after the 40 s dead timer) |
| 2 | `no shutdown` again | `[RECOVERED]` messages, no repeated alerts |
| 3 | Stop R3 in GNS3 | CRITICAL `unreachable` for R3, plus `neighbor_missing` on R1 and R2 |
| 4 | Wrong password in `.env` | CRITICAL `auth_failed` (not "neighbor missing") |
| 5 | `ip mtu 1400` on one side of a link | WARNING `neighbor_not_full` (stuck in EXSTART) |
| 6 | Add a 4th router without declaring it | WARNING `unexpected_neighbor` |

## Baseline: healthy network

```text
(paste output of: python -m ospf_monitor)
```

## Drill 1: link failure

**Action:** `R1(config-if)# shutdown` on `GigabitEthernet0/1`

```text
(paste monitor output)
```

## Drill 2: recovery

**Action:** `R1(config-if)# no shutdown`

```text
(paste monitor output)
```

## Drill 3: router powered off

**Action:** stop R3 in GNS3

```text
(paste monitor output)
```

## Drill 4: wrong credentials

**Action:** change `NET_PASSWORD` in `.env`

```text
(paste monitor output)
```

## Drill 5: adjacency stuck (MTU mismatch)

**Action:** `ip mtu 1400` on R1 `GigabitEthernet0/1` only

```text
(paste monitor output)
```

## Drill 6: undeclared neighbor

**Action:** connect and configure a fourth router, or remove an entry from `expected_ospf.yaml`

```text
(paste monitor output)
```
