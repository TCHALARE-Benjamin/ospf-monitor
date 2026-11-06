# Lab setup (GNS3)

![Lab topology](images/topology.svg)

## Components

| Device | Role | Notes |
|---|---|---|
| R1, R2, R3 | Routers running OSPF | Router image used: **FILL IN (for example Cisco IOSv 15.x, exact version)** |
| Ethernet switch | Management LAN | GNS3 built-in switch, no configuration needed |
| Cloud | Bridge between GNS3 and the host PC | Bound to the host's `tap0` interface |

> Router images are proprietary and are **not** included in this repository.

## Addressing

| Link | Subnet | Endpoints |
|---|---|---|
| R1 Gi0/1 to R2 Gi0/1 | 10.0.12.0/24 | R1 .1, R2 .2 |
| R1 Gi0/2 to R3 Gi0/1 | 10.0.13.0/24 | R1 .1, R3 .3 |
| R2 Gi0/2 to R3 Gi0/2 | 10.0.23.0/24 | R2 .2, R3 .3 |
| Management (Gi0/0 on each router, via switch) | 192.168.100.0/24 | R1 .11, R2 .12, R3 .13, host (tap0) .1 |

| Router | Loopback0 / OSPF router-ID |
|---|---|
| R1 | 1.1.1.1 |
| R2 | 2.2.2.2 |
| R3 | 3.3.3.3 |

OSPF process 1, area 0, `ip ospf network point-to-point` on the three links. The management network is not
advertised into OSPF, so breaking an OSPF link never cuts the SSH session used to monitor it.

## Router configuration

Ready-to-paste files: [`lab/R1.cfg`](../lab/R1.cfg), [`lab/R2.cfg`](../lab/R2.cfg), [`lab/R3.cfg`](../lab/R3.cfg).
After pasting each file, generate the SSH key separately (it takes a few seconds):

```text
configure terminal
crypto key generate rsa modulus 2048
ip ssh version 2
end
write memory
```

The lab credentials (`admin` / `change-me`) are throw-away values for an isolated lab. Use your own and keep them in `.env`.

## Management network on a Linux host

The Cloud node needs a host interface in 192.168.100.0/24. A TAP interface works well:

```bash
sudo ip tuntap add dev tap0 mode tap user $USER
sudo ip addr add 192.168.100.1/24 dev tap0
sudo ip link set tap0 up
```

In GNS3: right-click the Cloud, Configure, **TAP interfaces** tab, add `tap0`. Do not bind the Cloud to your real
Ethernet or Wi-Fi card. TAP interfaces do not survive a reboot, so re-run the three commands after restarting.

## Verification checklist

| Check | Command | Expected |
|---|---|---|
| Neighbors | `show ip ospf neighbor` on R1 | 2.2.2.2 and 3.3.3.3, both `FULL` |
| Routes | `show ip route ospf` on R1 | 2.2.2.2/32, 3.3.3.3/32, 10.0.23.0/24 |
| Data path | `ping 3.3.3.3 source 1.1.1.1` on R1 | success |
| SSH enabled | `show ip ssh` | SSH Enabled, version 2.0 |
| Host to router | `ping 192.168.100.11` from the PC | success |
