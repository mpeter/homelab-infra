# PiKVM LAN transfer-host candidate — Task 7.2

Prepared October 9, 2026. **Not executed, not deployed and not admitted for
live serving or switch writes.** This plan lets the recovery operator prepare
and review a bounded LAN server lifecycle for the
[Brocade recovery run sheet](brocade-recovery-run-sheet.md). The runtime is now prepared and reviewed offline;
its serving controller integration and actual LAN acceptance receipts remain missing.

The startup files and `.251` source below describe the current restore candidate.
The separate [synthetic qualification plan](lan-qualification-plan.md) prepares
a fixed laptop-read/PVE-deny phase with synthetic files before any restore.
Canonical immutable phase profiles and the preparation-only memory-source
adapter are now implemented locally. Owning-controller admission, remote probe
dispatch and installed acceptance remain open. The read-only launcher requires
an explicit phase; historical and rescue phases each contain only their selected
file. Do not broaden a phase allow rule or import startup merely to qualify
host serving.

## Candidate and existing evidence

| Field | Candidate / dated evidence |
| --- | --- |
| Host and bind | PiKVM `192.168.0.250/24`, interface `eth0` |
| Sole permitted IPv4 source | Brocade `192.168.0.251`, arriving on `eth0` |
| Service | Installed dnsmasq 2.93 with TFTP, DNS disabled, no inherited configuration |
| Daemon identity | `nobody`, UID/GID `65534:65534`; verify all real/effective/saved/filesystem IDs and supplementary groups |
| UDP destination ports | `69`, `51200–51207` on `192.168.0.250` |
| Historical transfer file | `brocade-startup-2026-10-06.cfg`; SHA-256 `bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101` |
| Rescue transfer file | `brocade-rescue-startup.cfg`; SHA-256 `97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b` |

The rescue transfer filename is a separately staged copy of the October 9
archive member `brocade-startup.cfg`. Keep each point's own manifest outside the
served root. Refresh the rescue point if the current switch baseline differs;
do not treat the dated hash as a permanently current configuration.

The `brocade_pikvm_recovery_preparation_2026_10_09` entry in
[inventory](../../inventory/network.yaml) records a strict existing-known-host
read at **07:37:44 UTC**: `.250/24`, a directly connected switch route, compiled
TFTP support, UID/GID 65534, no UDP 69 listener and no nftables rules. Its private
host receipt is
`inventory/local/network-maintenance-vendor-2026-10-09/pikvm-readonly-capability-refresh.json`.
Those are historical observations, not execution-time preflight. The dated
PiKVM/switch MAC correlation in the run sheet does not establish reachability
after restore, physical tracing or independent rescue access.

The **08:11:04–08:11:07 UTC** accepted
[isolated rehearsal](transfer_host_rehearsal.py) verified installed-host
synthetic reads, UID/GID, denied-source filtering, application rejections and
cleanup in a fresh network namespace. Its frozen source SHA-256 is
`f6b1f81ae8a5f0fb1c4a10a3ff33163925a177a50f9213f95ebd9ecc2148ccec`;
receipts are private under
`inventory/local/network-maintenance-vendor-2026-10-09/rehearsal-c549fd6db7d6`.
It accepts no LAN address, switch target or backup input. Do not remove its
namespace guards to turn it into this server.

At **15:46:00 UTC on October 9**, the reviewed fixed
[check launcher](invoke-lan-transfer-host.py) retained complete private PiKVM
observations, independently hash-verified locally. The expected address/direct
route, dnsmasq 2.93 TFTP capability, account IDs and free specified UDP ports
passed. The nft snapshot contained metainfo only, with no rule objects. Its
temporary source stage was removed. See `pikvm_lan_preflight_readback_2026_10_09`
in inventory. This is a dated read-only preflight, not permission to serve or
proof of installed mount, filtering, orphan handling or legacy firewall behavior.
Refresh observations and admission at execution.

## Fresh preflight before acquiring live resources

The future controller must bind a reviewed helper/source hash, PiKVM's accepted
strict SSH pin, a unique job token and the owning recovery workflow's concurrency
lock/pending record. Reject conflicting jobs and unexplained host or switch
drift. Use the run sheet's established exercise hours and admission gates.

Capture private, timestamped before-state with the rehearsal's structured
observations: network namespace identity; `ip -j -d link show`; `ip -j address
show`; IPv4/IPv6 routes for all tables; `ss -H -lntup`; and `nft -j list ruleset`.
Also retain relevant process identities, binary versions/hashes, filesystem
mount/free-space facts, daemon account IDs and existing serial owner identity.
Verify `.250/24` is still on the expected `eth0` and the route to `.251` uses
it. Reject any conflicting UDP 69 or transfer-port binding and any pre-existing
candidate table. Do not stop an existing service to obtain the ports.

Review existing input/output, bridge/netdev and legacy firewall policies, NAT,
other interfaces and routes. An empty dated nftables snapshot does not prove
the host currently has no filtering. A new chain's `accept` does not override
another chain's drop. If allowed traffic would be blocked, stop and prepare a
separate reviewed policy change; do not flush rules or relax existing policy.
Verify that the supervisor can install/remove the scoped table and start/stop
only its daemon. Preserve a usable administrative and serial rescue route.

## Private staging and daemon preview

Create a fresh job-owned runtime directory in verified volatile storage, with
bounded configuration sizes. Bind directory device/inode and hold a directory
FD for ownership checks. Keep receipts, controller files and diagnostics in a
root-owned `0700` directory, files `0600`. The served subtree must contain
**exactly the two regular startup files above**, no symlinks or extra hard
links. No private keys, decrypted archive trees, running configurations,
credentials or manifests belong in that subtree.

Follow the rehearsal's safe creation pattern: exclusive no-follow file creation,
hash/size verification before ownership handoff, then service-user ownership.
The served directories must be traversable by UID 65534 without granting access
to the separate receipt directory. Candidate modes are `0700` for service-owned
directories and `0400` for service-owned files. These stricter file modes need
their own installed-host permission/read test; the accepted synthetic rehearsal
used `0600`. These modes alone do not protect the content: the service owner
can chmod a file or replace directory entries. Enforce read-only access with a
separate, task-owned read-only bind mount under the root-owned private parent;
retain the original staging directory outside the served mount. Verify the
mount namespace, mount ID, source/target/root, and read-only/nosuid/nodev/noexec
flags before serving. Never remount an existing unrelated mount. Journal the
mount acquisition intent and observed identity, and reject collisions or drift.
Installed-host permission, read and write-rejection checks remain required.

The helper must validate all parents and the complete member set, then stop
privileged path-based ownership changes after handoff. Only hashes, sizes and
bounded status go to public output. TFTP carries plaintext.

This argument preview adapts the rehearsal's fixed dnsmasq invocation to the
candidate bind. `ROOT` is a validated absolute served-directory path supplied
as one argv element, not shell-expanded untrusted text:

```text
dnsmasq --keep-in-foreground --conf-file=/dev/null --no-hosts --no-resolv
  --port=0 --bind-interfaces --listen-address=192.168.0.250
  --enable-tftp=eth0 --tftp-secure --tftp-root=ROOT
  --tftp-port-range=51200,51207 --user=nobody --group=nobody
  --log-facility=- --pid-file=
```

First run the exact reviewed argv with `--test`; retain its status without
starting the daemon. Actual launch uses no terminal input and private stdout/
stderr, a foreground process handle, and supervisor/daemon parent-death handling.
Linux clears a parent-death signal when effective or filesystem UID/GID changes;
a signal installed before a privilege drop is insufficient evidence for daemon
orphan cleanup. Verify the installed daemon's actual behavior separately. A
supervisor deadline cannot stop an orphan after that supervisor is killed.
Verify `/proc/PID/stat` starttime, executable, argv, parent, namespace and socket
inodes. Require actual UID/GID 65534 in all four ID fields, supplementary groups
empty or only 65534, and the sole initial daemon UDP endpoint `.250:69`.
Reject wildcard, IPv6, loopback or other-interface listeners. During transfers,
verify daemon-owned transfer sockets stay on `.250` and within the chosen range.

## Scoped firewall transaction preview

Install filtering **before** starting the daemon. The supervisor substitutes a
validated hexadecimal job token into `homelab_pikvm_transfer_JOBTOKEN`; the name
is not caller-selected arbitrary nft text. Check absence immediately before the
transaction. `create table` also rejects an existing name. This is a candidate
batch for `nft -c -f -` first, then `nft -f -` only after live admission:

```text
create table ip homelab_pikvm_transfer_JOBTOKEN
add counter ip homelab_pikvm_transfer_JOBTOKEN allowed
add counter ip homelab_pikvm_transfer_JOBTOKEN denied
add chain ip homelab_pikvm_transfer_JOBTOKEN input { type filter hook input priority 0; policy accept; }
add rule ip homelab_pikvm_transfer_JOBTOKEN input iifname "eth0" ip daddr 192.168.0.250 ip saddr 192.168.0.251 udp dport { 69, 51200-51207 } counter name allowed accept
add rule ip homelab_pikvm_transfer_JOBTOKEN input ip daddr 192.168.0.250 udp dport { 69, 51200-51207 } counter name denied drop
```

The batch changes only its new table. Other traffic retains existing policy.
Source IP is a filter condition, not authenticated switch identity. Capture
the installed table's handle and exact structure, excluding changing counters
only for ownership comparison. Verify installation/read-back before launch.
The new LAN batch, collision rejection and cleanup need offline and installed
syntax tests; the loopback batch's success does not validate this adaptation.

## Required actual-path tests

Prepare named clients, their observed source addresses/interfaces and bounded
test operations before admission. Do not assign `.251` to a second LAN host,
spoof that source or add routes/aliases to make a test appear to come from the
switch. Loopback or namespace tests do not prove the actual `eth0` path.

An allowed complete read must originate from the verified `.251` endpoint,
finish within bounded deadlines, use the expected transfer-port range and
match the selected file's full size/hash. **A harmless switch-originated TFTP
read into a nonpersistent sink is not prepared or firmware-verified.** The
retained baseline manual and October 9 installed `copy tftp ?` help identify
stateful destinations only; no supported nonpersistent download sink was found.
Do not assume a failed import leaves its destination untouched. Successful
download acceptance remains open for an independently verified nonpersistent
operation or the separately admitted restore transfer. Do not import startup
configuration merely to qualify the server.

The manual's export command supports this **connectivity-only candidate**:

```text
copy startup-config tftp 192.168.0.250 brocade-connectivity-probe.cfg
```

At 15:27:57–15:28:01 UTC on October 9, the fixed `--export-help` inspection
verified three installed contextual queries, each cancelled without Enter:
`copy startup-config ?`, `copy startup-config tftp ?`, and
`copy startup-config tftp 192.168.0.250 ?`. They returned TFTP, server-address
and filename branches. Complete before/after running/startup baselines matched
the current rescue hash; see `brocade_export_help_readback_2026_10_09` in
[inventory](../../inventory/network.yaml). This verifies the export grammar,
not probe execution. Before execution, prove the pinned read-only daemon rejects
WRQ before ACK0 or DATA. Correlate the actual `.251` WRQ, returned ERROR and switch response, and
verify complete configuration baselines and the served tree remain unchanged.
An expected WRQ rejection does not prove a successful download, file hash or
the full transfer-port range. No export probe or LAN serving has run.

A denied test needs a real, identified LAN client with an address other than
`.251`. An October 9 local route read identified the operator workstation's
`192.168.0.183` on `enp82s0u2u1u2` as a candidate for traffic to `.250`; the
private route receipt is `inventory/local/pikvm-lan-test-candidate-2026-10-09/`.
Refresh this source/interface before testing. No probe or path-independence test
has run, and the route alone does not establish packet arrival at the filter. For UDP 69
and each of 51200–51207, correlate bounded probes with arrival on PiKVM and an
increase in this table's denied counter, with no data response. A timeout alone
could be upstream loss. Preserve existing firewall policy even if it prevents
the probe from reaching this chain. Prepare missing/traversal/write-request
rejection and file-tree-unchanged checks in the reviewed test harness; the
isolated rehearsal's tests cannot be relabeled as actual LAN tests.

### Download destination evidence

The retained FastIron 08.0.30 administration guide documents downloads to
startup configuration (printed page 100), running configuration (pages 104–105)
and primary/secondary flash images (page 105). Those destinations change device
state. Its `verify` command checks an existing flash image (page 93), not a TFTP
download. The installed cancelled help also lists `license` and
`system-manifest`; neither is established as a harmless temporary destination.
No harmless switch download sink has been verified.

The guide is vendor-authored material from a nonvendor mirror; its recorded hash
does not establish publisher authenticity or exact installed patch behavior.
See the retained-manual provenance in
`inventory/local/network-maintenance-vendor-2026-10-09/` and the installed
restore-help evidence. The extraction text used for this lookup was removed;
the retained kit and its original PDF hashes remain unchanged.

Prepare host qualification with fixed synthetic files and identified real LAN
clients separately from device restore acceptance. The client scope and probe
protocol still need implementation and review. A startup-config import must not
be used merely to qualify the transfer host; the actual switch download remains
part of the controlled restore exercise. A synthetic read from another client
cannot prove switch-originated transfer or a restored device.

## Stop, interrupted cleanup and verification

Before acquisition, the future helper must have tested SIGHUP/SIGINT/SIGTERM
cleanup, partial-launch failures, loss of its SSH controller and bounded local
supervision. Journal each acquisition privately before exposing service.
Cleanup must run after acceptance failure as well as success. SIGKILL or host
failure cannot guarantee automatic cleanup; retain a precise recovery receipt.

1. Stop only the owned dnsmasq process, bound to its retained handle, PID,
   starttime, executable and job identity. Send TERM, wait a bounded interval,
   and use KILL only against the same still-owned process if required. Do not
   use broad name matching, `killall` or stop a system service. Verify its socket
   inodes/listeners and any owned children are gone before removing filtering.
2. Verify namespace and the exact owned table identity/structure again. Remove
   only that table with `nft delete table ip homelab_pikvm_transfer_JOBTOKEN`.
   If ownership has changed, do not delete blindly. Never flush or restore the
   host ruleset. Verify table absence and that unrelated rules remain unchanged.
3. After the daemon is gone, verify the exact owned mount identity in the same
   mount namespace and unmount only that mount without lazy or force options.
   Verify mount absence before deleting its mountpoint or source files. A busy,
   replaced or uncertain mount leaves the pending record and requires recovery;
   never unlink through an uncertain mount. Remove only the two staged plaintext
   files and owned runtime directories after FD/device/inode checks; reject
   unexpected entries or links. Preserve
   private failure/cleanup receipts separately. Unlinking is not secure erasure;
   volatile staging and independently protected recovery artifacts remain part
   of the containment plan. Verify no plaintext staging remnants remain.
4. Capture fresh after-state and compare with the before-state. Reuse the
   rehearsal's explicit normalization exclusions: address lifetimes, route
   expiry, nft counters/element expiry and listener queue quantities. Retain raw
   snapshots too. Equality does not prove those excluded quantities were
   unchanged or that no transient disruption occurred. Do not normalize away
   routes, addresses, interfaces, process identities, rules or failed cleanup.
   Check serial owner and ordinary host/critical traffic separately.

Every failed phase must retain timestamp, source hash, bounded failure stage,
daemon identity/log status, resource-acquisition status and per-resource cleanup
results. A timeout or unknown cleanup state is failure, not permission to retry
or delete another job's resources. An orphan recovery procedure must use this
same ownership evidence and exact resource names, without host-global rollback.

## Supervisor-loss guardian preparation

The prepared internal guardian directly owns the daemon
child and its retained process handle. It observes supervisor loss and a bounded
local deadline independently of the daemon's credential changes. The daemon
must inherit no liveness-channel endpoint. Startup handoff, normal stop and
abrupt supervisor loss must converge on stopping and reaping that same child;
process-name or `/proc` matching is not permission to signal another process.

After supervisor loss, the guardian must leave firewall, mounts, staged files
and pending records for ownership review. Normal supervisor cleanup requires
daemon exit, socket evidence and guardian acknowledgment before removing those
resources, and guardian reaping before clearing pending state. Guardian SIGKILL,
host loss and unknown descendants remain explicit reconciliation conditions.

An October 9 network-disabled pinned-image test used real `prctl` and UID/GID
changes to 65534: the parent-death signal changed from SIGTERM (15) to unset (0).
It launched no child or daemon and verifies the workstation kernel premise only.
See `pikvm_lan_guardian_credential_drop_premise_2026_10_09` in inventory.

The revised runtime passed 59 runtime tests plus 13 invocation tests on both
the host and exact network-disabled pinned image. The host skipped the single
root-only credential-drop test; the pinned image ran it as root with no skips.
Real synthetic processes exercised supervisor SIGKILL/SIGSTOP, EOF, deadline
expiry, blocked exec, credential drop, normal stop, escalation, guardian loss,
descriptor closure and decoy survival. Four regression checks cover delayed
guardian scheduling, queued START expiry and supervisor loss before handoff.
The absolute deadline is captured before fork and checked before daemon birth
and birth handoff. Ruff, format, default mypy and independent Python/security
reviews passed; see `pikvm_lan_guardian_runtime_preparation_2026_10_09` in inventory.

An unproven child exit retains the owning guardian and blocks dependent cleanup;
bounded signal attempts do not guarantee an uninterruptible kernel task exits.
These local checks cannot establish installed PiKVM behavior, file-serving
acceptance or a completed device restore. Public serving and
qualification/restore admission remain closed during preparation.

## Verified runtime preparation

The earlier fixed [LAN runtime](lan-transfer-host.py) snapshot and its tests
passed 35 host and 35 exact pinned, network-disabled tests, Ruff, format, default mypy and
independent Python/security review. See
`pikvm_lan_transfer_runtime_preparation_2026_10_09` in
[inventory](../../inventory/network.yaml) for source-bound private evidence.
The guardian revision above supersedes that source snapshot. The bind-mount
tests use simulated mount observations and real private files;
they establish custody checks and operation ordering, not installed enforcement.

`--check` performs fixed host reads and returns complete private observations.
`--serve` rejects before resource acquisition because the owning recovery
controller is not integrated. The prepared internal lifecycle is not an admission
bypass. Installed read-only mounts, daemon lifetime/orphan handling, filtering,
permitted/denied traffic and real recovery acceptance remain unverified.

## Remaining implementation and admission work

Preserve the isolated rehearsal and the reviewed separate LAN runtime. Extend
tests and repeat frozen review when that runtime changes. Integrate start/stop, failures,
pending records and receipts into the owning recovery controller. Prepare and
verify the actual allowed/denied test operations, fresh host preflight and
installed binding/filtering/cleanup. Run-sheet links and execution receipts are
owned by the recovery workflow. Until those gates pass, this is a candidate
plan and Task 7.2 remains open; no switch transfer, restore or independence is
claimed.

## Sources

The fixed lifecycle patterns come from the linked rehearsal and dated inventory.
Option semantics and scoped nft syntax were checked against the primary
[dnsmasq manual](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html) and
[nftables manual](https://netfilter.org/projects/nftables/manpage.html).
Installed-version checks and actual receipts remain required for the candidate.
The export preview is documented on page 100 of the retained vendor-authored
[FastIron 08.0.30 manual mirror](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-adminguide.pdf);
its publisher authenticity remains unverified. The installed export grammar
was separately verified by the dated cancelled queries above.
[RFC 1350 section 4](https://www.rfc-editor.org/rfc/rfc1350.html#section-4)
distinguishes WRQ acceptance from an ERROR response. Neither source proves an
installed-host test or a successful switch download.

Parent-death clearing semantics come from the primary
[Linux PR_SET_PDEATHSIG documentation](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html).
They identify a lifecycle risk, not acceptance of the installed dnsmasq behavior.
