# Networking plan

## Known current state

- PVE management address is recorded only in the ignored local inventory.
- iDRAC management address is recorded only in the ignored local inventory.
- Gateway and DNS addresses remain local configuration inputs.
- The 2026-10-05 UniFi read-only observation is in
  [`inventory/network.yaml`](../inventory/network.yaml). The gateway is a UDM
  SE on UniFi OS 6.0.11 / Network 10.6.106. Its `Default` network is
  `192.168.0.0/24`, with DHCP server pool `192.168.0.6–192.168.0.254`,
  86,400-second leases, and `localdomain` suffix. The `kcd/m` SSID uses the
  native network. One-Click WireGuard uses `192.168.4.0/24`; Teleport uses
  `192.168.1.0/24`.
- The Brocade configuration baseline and VLAN observations remain dated
  2026-09-19 in the inventory. A read-only PiKVM serial readback on 2026-10-05
  confirmed the ICX6610-48P is standalone on FastIron `08.0.30uT7f3`; ports
  `1/3/1` and `1/2/2` are up at 10G. The `1/2/2` far end remains unverified.
  Existing 2026-09-19 running/startup captures match the hashes in the ignored
  local inventory manifest, but are not encrypted off-host or restore-tested.
  The paginated 2026-10-05 console output was not retained as a complete
  current backup. Task 7.2 still requires current encrypted off-host
  configurations and recovery evidence before network writes.
- A 2026-10-05 read-only Brocade web check returned HTTP 200 at `/` with page
  title `Web Management Login` and server header
  `Allegro-Software-RomPager/5.40`; TCP 443 refused the connection. In a later
  personal Chrome check, `/Home` loaded the switch management UI and showed a
  `Logout` link. A fresh HTTP request without the Chrome session received
  HTTP 401 for `/Home`, confirming authenticated WebUI access through Chrome;
  how that session was established remains unknown. TCP/23 is already open.
  On 2026-10-05, a Telnet login as `root` succeeded with an operator-provided
  credential, and read-only `show version` returned to the prompt after one
  pager. Telnet carries credentials in cleartext; this test stayed on the
  management LAN. On 2026-10-06, the credential's GNOME keyring readback
  matched the supplied value before `/tmp/pw.txt` was deleted; the value is not
  recorded in this repository. Root access does not prove the read-only
  automation identity required by task 7.2. A strict-host-key SSH attempt with
  legacy algorithms scoped to that command stopped at host-key validation
  (`invalid key length`); a retry through the task-scoped legacy client was
  denied before a password prompt, so no password or remote command was sent.
  Task 7.2 still requires a current encrypted off-host configuration backup,
  recovery evidence, and a dedicated read-only identity before account or
  configuration changes.
- A 2026-10-05 read-only UniFi console check showed the UDM SE online and up to
  date, with Network 10.6.106 and UniFi OS 6.0.11. Its backup/restore screen
  listed an entry labeled `Oct 3, 06:54` and showed Local and Cloud source tabs;
  the selected source and UI timezone were not established. No backup was
  downloaded, encrypted off-host, or restore-tested. The screen warned that a
  restore replaces current system data and configuration. A dedicated
  read-only automation identity remains unproven. The dashboard also showed
  `Safe Mode Active`; its meaning was not determined.
- A 2026-10-06 read-only backup-list inspection verified the selected Local
  source has three entries and the selected Cloud source shows 21 entries;
  both list `Oct 3, 06:54` as their newest label. This resolves the earlier
  source-selection uncertainty. The UI timezone, exported file format,
  included backup scope, and automation download permission remain unverified.
  A Cloud entry is not proof of a usable recovery copy. No backup was generated,
  downloaded, or restored; Task 7.2 remains open. See
  `unifi_backup_source_readback_2026_10_06` in the inventory. The separate
  Network View identity has passed scoped object reads, which do not prove
  backup access.
- VLAN 128 was retired from the lab path.
- Hardware includes four Broadcom 10 GbE ports and a Mellanox ConnectX-3.
- The workstation had only `192.168.0.0/24` and its default route in the live
  IPv4 routing table. Its Podman networks use `10.88.0.0/16` and
  `10.89.0.0/24`; `10.72.0.0/16` did not overlap those routes at capture.
  Recheck routes, including any connected VPN, before applying the plan and
  before OpenShift provisioning.
- A 2026-10-06 read-only UniFi inspection found one port-forwarding row,
  targeting a household computer rather than the recorded PVE/iDRAC endpoints.
  Its detail offered `Resume`; later inspection of the captured API response
  dated 13:04:33 EDT confirmed the sole forward has `enabled=false`.
  Internet 1 showed UPnP
  unchecked and IPv6 Connection set to Disabled. The VPN server list showed
  One-Click VPN (WireGuard, port 51821) and Teleport; no peer configuration or
  client connectivity was tested. Dated evidence and remaining limits are in
  `inventory/network.yaml` under `exposure_inspection_2026_10_06` and
  `ui_api_body_inspection_2026_10_06`, with private endpoint details and captures
  in their linked local evidence directories.
  Task 7.7 still needs complete firewall and upstream exposure inspection,
  trusted administration endpoints, VPN connectivity, and allowed/denied path
  tests. No settings changed; these observations do not establish that all
  management services are unreachable from the internet.
- Later scoped HTTPS collection reads on 2026-10-06 confirmed zero legacy
  firewall rules, firewall groups, or static routes; one disabled port forward;
  and 64 enabled predefined zone policies. The settings API confirms UPnP and
  NAT-PMP disabled. The gateway reports WAN1 up with a global address. See
  `unifi_exposure_collection_readback_2026_10_06` in the inventory. Effective
  policy order, upstream filtering, VPN connectivity, and actual denied access
  from outside the network remain untested.
- Clean Brocade running/startup captures from 2026-10-06 now match after
  terminal-control rendering and pass the pinned image's offline parser checks.
  An encrypted real-capture artifact is retained privately on the workstation
  with exact local decryption verified using its separate keyring key. See
  `brocade_telnet_capture_readback_2026_10_06`,
  `brocade_configuration_parser_readback_2026_10_06`, and
  `brocade_encrypted_configuration_readback_2026_10_06` in the inventory.
  Dedicated switch audit access and device restoration remain open; Task 7.2 is incomplete. Subsequent UniFi export and
  independent Drive artifact recovery are recorded below.
- An existing UniFi Local backup labeled `Oct 3, 06:54` was subsequently
  downloaded as an opaque `.unifi` file and encrypted on the workstation.
  Exact local archive decryption and vendor-file hash recovery passed; see
  `unifi_backup_download_encryption_readback_2026_10_06` in the inventory.
  Its contents, scope, and inclusion of the latest controller changes remain
  unverified. No new backup generation or device restoration occurred.
- A later Owner-triggered Local backup created at 21:40:48 UTC on 2026-10-06
  was downloaded and encrypted, with exact local archive/vendor-file recovery
  verified. Controller metadata declares successful Network, Protect, and
  Innerspace captures plus users, on firmware 6.0.11 in America/New_York.
  See `unifi_current_backup_readback_2026_10_06` in the inventory. Its opaque
  payload remains unverified; the list's 463,742-byte size differs from the
  received 463,216-byte file, with semantics unresolved. This was a backup
  operation; network settings and device restoration were not changed or run.
- Both encrypted artifacts were uploaded to personal Google Drive. Ordinary
  personal Chrome downloads matched their source ciphertext hashes; decryption
  using the existing workstation keyring recovered matching configuration and
  vendor-file hashes. See `network_google_drive_recovery_readback_2026_10_06`.
  The operator subsequently authorized storing the recovery key beside those
  artifacts. A downloaded matching key decrypted both without keyring lookup;
  see `network_google_drive_key_recovery_2026_10_06`. Device restoration and
  recovery of lost Drive account access remain untested.

## Target design

Use a VLAN-aware Proxmox bridge over a two-port active-backup bond. Preserve a
known-good management path while introducing the bond and trunk. A second link
protects against a port, optic, or cable failure; it does not make the Brocade
switch redundant. The target below is the selected design for task 7.1; it is
not applied state on the UDM, ICX, or PVE.

Proposed logical networks:

| VLAN | Purpose | Exposure |
|---:|---|---|
| 1 | Existing `192.168.0.0/24` household LAN | Preserve as the current user and transition network |
| 10 (`10.72.10.0/24`) | Management: UDM, Brocade, PVE, iDRAC, UPS, NAS admin | Named admin laptop and named WireGuard peers only |
| 20 (`10.72.20.0/24`) | Development systems | User clients; no direct management access |
| 30 (`10.72.30.0/24`) | OpenShift and disposable labs | Explicit service access and controlled internet egress |
| 40 (`10.72.40.0/24`) | Shared services and NAS file services | Per-service access from named client networks |
| 50 (`10.72.50.0/24`) | PVE-to-NAS storage traffic | Static endpoints only; no gateway, DHCP, or internet route |
| 132 | Existing legacy Deckpin network | Preserve; not part of the R720 target |

The routed VLANs use the contiguous `10.72.0.0/16` block and use the UDM as
their only gateway at `.1`. Reserve `.2–.99` for stable infrastructure and
service addresses, `.100–.199` for DHCP clients, and `.200–.254` for future
growth. Keep VLAN 50 static and unrouted so the PVE/NAS storage path does not
hairpin through the UDM. Keep the current VLAN 1 subnet, DHCP pool, and
`localdomain` suffix unchanged until the replacement management path has
passed its read-back and rescue tests.

### Initial address and reservation plan

These are target addresses, not current reservations or live configuration.
Management interfaces use device-side static addresses so rescue access does
not depend on DHCP. VM and service addresses use static guest configuration or
explicit reservations in the managed network state.

| Network | Target names and addresses |
|---|---|
| VLAN 1 | `admin-laptop` `192.168.0.183` as a DHCP reservation after matching the current lease to the operator workstation; keep its MAC in the private inventory |
| VLAN 10 | `udm01` `.1`, `sw-core01` `.2`, `pve01` `.10`, `idrac01` `.11`, `nas01` `.12`, `ups01` `.20` |
| VLAN 20 | Development guests from `.100–.199`; stable guests receive named reservations from `.2–.99` |
| VLAN 30 | `ocp01` `.10`; reserve API and ingress addresses after release and topology are selected |
| VLAN 40 | `idm01` `.2`, `aap01` `.3`, `files01` `.10` |
| VLAN 50 | `pve-storage01` `.10`, `nas-storage01` `.11`; device-static, no DHCP |

The NAS target has separate admin, client-share, and storage interfaces on
VLANs 10, 40, and 50. Bind or firewall management and share services to their
intended interfaces during implementation. `files.lab.kcd.one` is the
household SMB endpoint; PVE uses the VLAN 50 endpoint for storage traffic.

Use `lab.kcd.one` as an internal split-DNS zone and `LAB.KCD.ONE` as the
planned IdM realm. Accepted [ADR 0017](decisions/0017-propose-independent-management-dns.md)
assigns exact management names to the UDM now, with IdM service DNS later under
its recovery gate. Installed record/forwarding precedence remains unverified. Do not create public host A/AAAA records;
VLAN 1 keeps its existing `localdomain` setting. DNS-01 certificate work and
public-zone access are deferred to task 7.7.

### Access boundaries

- Deny routed inter-VLAN traffic by default.
- Permit only the reserved `192.168.0.183/32` admin laptop on VLAN 1 and
  explicitly named WireGuard peers from `192.168.4.0/24` to management
  endpoints on VLAN 10;
  deny other household and Teleport clients from VLAN 10. Preserve the
  current VLAN 1 management route during transition until VLAN 10 access and
  the rescue path are tested.
- Allow VLAN 1 clients to reach `files01` only on SMB (TCP 445). Permit NFS on
  VLAN 50 only between the named PVE and NAS addresses.
- Permit VLANs 20 and 30 to reach only required DNS, NTP, IdM, registry, and
  application ports on VLAN 40. Permit the explicitly selected development
  clients to reach OpenShift API/ingress ports on VLAN 30.
- Keep VLAN 30 isolated from VLANs 1 and 10. Allow only approved egress and
  explicit service dependencies.
- Permit management interfaces only from the admin sources; do not forward
  PVE or iDRAC from WAN. Preserve existing forwarding behavior until its
  purpose and exposure are audited, and do not treat this design as evidence
  that a WAN review has passed.

## Management access

- Reach PVE and iDRAC through the trusted LAN or VPN.
- Use internal DNS names and trusted certificates.
- Do not publish either interface directly to the internet.
- Create named administrator accounts and narrowly scoped automation tokens.
- Preserve a tested emergency local credential outside the automation system.

A read-only workstation TLS check on October 9 found that PVE's presented leaf
names its current IP, but its issuer is not trusted by the workstation. The
recorded TrueNAS and iDRAC endpoints present self-signed leaves that do not name
their current IPs. See `management_tls_readback_2026_10_09` in
[inventory/network.yaml](../inventory/network.yaml) for fingerprints and
provenance. These are presented-leaf observations, not authenticated device
configuration reads or accepted administration identities.

The TrueNAS leaf matches the October 3 15:23 observation; the different 14:28
fingerprint remains unexplained. A strict-host-key SSH attempt to corroborate
VM 200's current attachment failed authentication, so that attachment and the
configured TrueNAS certificate selection remain unverified. Guest alerts were
not refreshed. Task 7.7 still requires the planned DNS identities, certificate
installation and trusted client verification, private VPN acceptance, and actual
allowed/denied network tests. Local TLS checks do not prove WAN isolation.

A subsequent read-only check restored the existing PVE password-from-keyring SSH
path by selecting the existing user D-Bus session. The cluster CA retrieved over
strict-host-key SSH verified the same PVE leaf and its IP name in a process-local
TLS context. System and browser trust were unchanged; the planned lab DNS
identity is not installed. See `management_identity_readback_2026_10_09` in
inventory. VM 200's configured MAC matches the workstation's cached TrueNAS
neighbor, but that neighbor is STALE and PVE had no matching neighbor entry.
This corroborates the recorded attachment without proving a fresh neighbor
response or authenticating TrueNAS's certificate configuration. Those guest
configuration and alert checks remain open.

The October 9 personal-Chrome WebUI follow-up freshly confirmed the selected
GUI certificate is `truenas_default`, with `CN=localhost` and
`SAN=DNS:localhost`. Earlier authenticated selected-object reads are also
recorded in `inventory/storage.yaml`; the preceding statements describe the
limits of those individual October 9 TLS/SSH checks. The certificate page did
not display a fingerprint, so this pass does not establish a fresh object-to-leaf
fingerprint match or resolve the earlier differing fingerprints. Endpoint trust
remains open.

The refreshed alert panel showed a warning about deprecated REST API
authentication, not an empty alert list. The dashboard showed `tank` ONLINE with
0 of 8 disks reporting errors. No alert was dismissed, setting changed, or
backup/test run. See `truenas_management_webui_readback_2026_10_09` in inventory.
Before upgrading TrueNAS, identify and migrate remaining REST integrations; the
warning alone does not identify their current callers or prove ongoing use.

Task 7.7's [implementation proposal](../network/management-access/implementation-plan.md)
records exact certificate targets, maintenance ownership, validation and rollback
gates. [Accepted ADR 0017](decisions/0017-propose-independent-management-dns.md)
resolves the forward dependency on Group 8 IdM without weakening the independent
recovery gate. The operator accepted UDM management DNS with IdM service DNS later on
2026-10-09; ADR 0014 is superseded for management authority only. Live DNS
is not yet applied. UniFi local-record precedence and forwarding still need
read-back before implementation.

## Configuration ownership

| Surface | Desired-state owner | Operational owner | Adoption rule |
|---|---|---|---|
| Brocade switch | AAP project and reviewed CLI templates | AAP jobs over SSH | Back up and normalize the running configuration before the first write |
| UniFi networks, WLANs, DHCP, DNS, and firewall policy | Dedicated OpenTofu state | AAP backup and health jobs | Import existing objects before any apply |
| Proxmox host bridges and bonds | Workstation-runnable `host/pve/` maintenance code under ADR 0008 | AAP may invoke the same code and verification jobs | Preserve the current management path until the replacement passes tests |
| VM interfaces | OpenTofu Proxmox state | AAP verification jobs | Review VM network changes separately from the host cutover |
| Guest network configuration | cloud-init, Ignition, then AAP | AAP | Change only after the upstream VLAN and routing path exists |

### Task 7.5 bond preparation and acceptance

The initial bond test kept the management IP, gateway, and guest bridge name
stable to isolate that change. The temporary DHCP address is disposable;
subsequent changes must preserve reachable management and verified host identity,
then update DNS, inventory, and connection references to the accepted address.
Introduce VLAN management under task 7.6 only
after the bond has passed its own acceptance; combining those changes would
make a loss of access harder to diagnose. The host-network owner above follows
[ADR 0008](decisions/0008-cut-over-r720-changes-to-versioned-control.md) and
[R720 change control](r720-change-control.md), rather than a host-network
resource in the VM OpenTofu state.

Before rendering a candidate `/etc/network/interfaces`, capture the complete
current file and included files, active and pending PVE network configuration,
addresses/routes, bridge membership/VLANs, and NIC MAC/PCI identities. Match
both selected host NICs to independently observed switch ports and cable
paths. The historical 10G switch link alone does not prove that mapping.
Reject a candidate whose standby interface is used by another bridge, bond,
guest passthrough, or management path. Preserve all unrelated stanzas and
validate the candidate using the installed network tooling without applying it.

The versioned maintenance path must bind its preview to the captured baseline
hash, refuse drift, and provide check, bounded apply, and rollback/read-back.
Its rollback restores the exact pre-change configuration through the tested
out-of-band path. Current encrypted off-host network configuration captures
and the tested rescue path remain task 7.2 prerequisites. Do not apply a bond
merely to validate the preview.

Acceptance requires live bond mode, selected members, active slave, addresses,
routes, and bridge membership to match desired state; management must work
from the authorized workstation and the out-of-band route. Then disconnect
one selected cable at a time, verify management and reproducible guest traffic,
restore it and read back link recovery, and repeat for the other member.
Record each physical cable/port identity and result. A successful apply or
both links showing up does not replace the disconnect tests. Leave task 7.5
unchecked until these results exist.

On 2026-10-06, the initial key-only SSH attempt was denied authentication.
A subsequent strict-host-key inspection using the previously established PVE
keyring credential succeeded. `vmbr0` retains its existing address/gateway and
has `nic0` as its sole physical member; `nic0` reports a 10G link. No pending
`interfaces.new` or entries in `interfaces.d` were observed. The other six
physical NICs were administratively down and reported no detected link; that
does not prove their cables are absent. No bond is configured. Dated NIC
PCI/driver evidence is recorded under `pve_network_baseline_2026_10_06` in
`inventory/network.yaml`; MACs and raw captures remain in the linked private
directory. Neither the second bond member nor its switch/cable mapping is
accepted yet. No network setting changed.

A subsequent paired read at 21:50 UTC correlated the current `nic0`/`vmbr0`
MAC with Brocade port `1/2/2`, which reports Up, 10G, and PVID 1. See
`pve_brocade_port_correlation_2026_10_06` in `inventory/network.yaml` for
dated capture provenance. This establishes the learned forwarding path; it
does not independently trace the physical cable. LLDP reports "LLDP is not
running." No other physical NIC MAC was observed in the switch table, so
the second bond member and its cable/port identity remain unverified.

The operator subsequently clarified that existing additional links are
available and directed selection of one. The selected standby candidate is
`nic5`, the first Mellanox port (`0000:48:00.0`, device port 0). A fresh
read reports DAC and 40G, administratively down, with no bridge/bond master.
See `pve_standby_candidate_selection_2026_10_06` in the inventory. Remote
switch termination and operational carrier still need verification; admin-down
evidence does not establish that another cable must be installed.

The UniFi provider is selected only after recording the controller product,
version, and available API. The former
[`paultyng/unifi` provider](https://github.com/paultyng/terraform-provider-unifi)
is archived; its name must not be copied into a new stack by habit. Evaluate a
current Integration API provider and the community fork against a read-only
export, then pin the chosen provider and document the result.

The historical Ansible
[`community.network` ICX collection](https://github.com/ansible-collections/community.network)
is also archived and its ICX modules are deprecated. If the exact switch and
firmware pass a compatibility test, pin the last usable release in a
Brocade-only execution environment. Otherwise use reviewed `ansible.netcommon`
CLI operations or a small adapter with captured-output tests. Do not let this
legacy dependency enter the general RHEL or platform execution environment.

## Change and recovery protocol

1. Capture controller and switch versions, running configuration, object IDs,
   port state, VLAN membership, DHCP scopes, firewall rules, and topology.
2. Store raw backups in encrypted off-host storage. Commit only reviewed desired
   state with credentials, password hashes, private keys, and sensitive exports
   removed.
3. Prove read-only access with dedicated automation identities.
4. Import UniFi objects into a separate state backend and require a no-change
   plan before edits.
5. Render and review Brocade commands, take a fresh backup, then apply a single
   bounded change through an AAP workflow.
6. Read back the affected controller objects and switch commands, then test the
   permitted and denied traffic paths.
7. Restore the previous configuration through the out-of-band path if
   management reachability or policy validation fails.

The initial Brocade work must leave port `1/2/2` and the current PVE management
path intact until the redundant bond and trunk are proven. iDRAC or a physical
console is the rescue path for host-network changes; the switch must also have
a tested console or configuration-reload recovery procedure before disruptive
automation is enabled.

## Automation identities

- Use a named, least-privileged UniFi API identity or API key supported by the
  selected provider. Do not automate with a personal administrator session.
- Prefer SSH keys for the Brocade automation identity. Store enable credentials,
  if required, only in AAP credentials or an encrypted secret store.
- Keep endpoints and exact device inventory in `inventory/local/`, which is
  excluded from Git.
- Keep emergency credentials outside AAP so recovery does not depend on the
  platform being healthy.

## Future experiments

- Compare VirtIO and SR-IOV networking for selected VMs.
- Reserve direct device assignment for workloads that can tolerate reduced
  migration flexibility.
- Use the Mellanox adapter for a dedicated backup/storage path or lab testing
  after the primary bridge is stable.
- Work through the staged ICX experiments in
  [`brocade-projects.md`](brocade-projects.md), starting with read-only inventory
  and telemetry.
