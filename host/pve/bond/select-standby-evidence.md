# Transient nic5 selection evidence

`select-standby.py` is a bounded host-side check, not a failover test. It
selects the already configured `nic5` member by writing only
`bond0/bonding/active_slave`, captures Fedora VM100's selected egress on
physical `nic5`, and always requests `nic0` restoration. The script then reads
back the bond, USB management path, both guests and the unchanged guest config
snapshot. It does not edit or reload `/etc/network/interfaces`.

Run it only from the accepted PVE USB-management route after current recovery
and network-change controls admit the observation. The helper requires
`tcpdump`, the adjacent `check-bond.py`, root on hostname `pve`, and the exact
accepted interfaces SHA embedded in the script. It requires both bond members
up at 10G/40G, the USB NIC at `192.168.0.190/24` with its accepted hardware
identity and default route through `192.168.0.1`, and both VMs running.

When the helper reports `nic5_selected`, it prints a random root-owned mode-0600
evidence path in `/run`. Within the displayed hold window, collect fresh
read-only evidence from Fedora VM100 and the Brocade MAC table. The Fedora
receipt must establish `eth0`, `.114`, its accepted MAC, a successful TCP 443
connection to the gateway, a cache-disabled network DNS answer from the
gateway, and verified HTTPS 200 to `https://example.com/`. The Brocade readback
must show the Fedora MAC learned on port `1/2/6`, VLAN 1, forwarding. Keep the
source command outputs and receipts privately; do not copy credentials or raw
packet data into the JSON.

The selected interval has a hard deadline covering the evidence wait, host
snapshots, capture stop and decode. A watchdog restores `nic0` at the deadline;
SIGHUP, SIGINT and SIGTERM also trigger restoration and final read-back. Capture
is limited to 4096 packets at 64-byte snap length and the helper rejects a pcap
over 1 MiB, evidence JSON over 16 KiB or decoded output over 1 MiB. Packet
acceptance requires the exact Fedora Ethernet source MAC and IP, and a numeric
tcpdump timestamp inside the selected observation window; a matching destination
MAC or a packet captured before selection is insufficient.

Atomically replace the evidence path with one newline-terminated JSON object
of this shape, using UTC timestamps with microsecond precision from the actual
observations and lowercase SHA-256 values of the separately retained evidence
receipts. Preserve the fractional second: flooring a valid observation to a
whole second can place it before the selector's exact start boundary. The
selector still rejects timestamps outside its actual observation window;
timestamp precision does not establish clock agreement between machines.

```json
{
  "fedora": {
    "observed_at": "2026-10-10T17:13:10.612345Z",
    "source_interface": "eth0",
    "source_address": "192.168.0.114",
    "source_mac": "bc:24:11:f0:d6:4d",
    "traffic_receipt_sha256": "<64 lowercase hex characters>",
    "dns_receipt_sha256": "<64 lowercase hex characters>",
    "gateway_tcp_443": true,
    "dns_server": "192.168.0.1",
    "dns_cache_disabled": true,
    "dns_query_name": "example.com",
    "dns_network_answer": true,
    "https_url": "https://example.com/",
    "https_status": 200,
    "https_tls_verified": true,
    "https_peer_address": "<public IPv4 from the Fedora HTTPS receipt>"
  },
  "switch": {
    "observed_at": "2026-10-10T17:13:12.345678Z",
    "mac": "bc:24:11:f0:d6:4d",
    "mac_table_receipt_sha256": "<64 lowercase hex characters>",
    "port": "1/2/6",
    "vlan": 1,
    "forwarding": true
  }
}
```

Write through a temporary file with mode 0600 in `/run`, then rename it to the
printed path. The helper validates the evidence fields, hashes, timestamps and
their overlap with the active window; it does not independently authenticate
the contents behind those receipt hashes. Review the retained source receipts
before recording acceptance. A passing result means only that real Fedora
gateway/DNS/WAN traffic was captured leaving `nic5` while the contemporaneous
switch readback learned that guest MAC on the standby port, and that `nic0` was
restored and read back. It does not claim uninterrupted continuity or physical
disconnect acceptance.
