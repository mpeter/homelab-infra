# Synthetic LAN qualification — Task 7.2

This prepares the transfer host before a device restore. No qualification,
serving or restore has run. The runtime now has fixed qualification, historical
and rescue profiles; these profiles are local implementation preparation.
Public serving and recovery-controller qualification/restore admission stay
closed until source-bound integration and execution gates pass.

## Fixed phases and clients

Use one reviewed runtime with explicit immutable phase profiles. Never broaden
the source allow rule to admit multiple clients or change it during a transfer.

| Phase | Permitted source | Served members | Evidence it can establish |
| --- | --- | --- | --- |
| Qualification | Laptop `192.168.0.183` | `qualification-1024.bin`, `qualification-513.bin`, fixed deterministic bytes | Synthetic read, custody, installed daemon/mount/filter and cleanup checks |
| Historical restore transfer | Switch `192.168.0.251` | Only the selected historical startup file | Actual switch download as part of admitted historical restore |
| Rescue restore transfer | Switch `192.168.0.251`, refreshed after historical restoration | Only the selected current rescue startup file | Actual switch download as part of admitted return to rescue state |

Qualification uses PVE `192.168.0.188` as its separate denied candidate. The
October 9 strict-SSH readiness read found existing Python 3.13.5 and `ip`, and
a route to PiKVM through `vmbr0` sourced from `.188`. The laptop route uses
`enp82s0u2u1u2` sourced from `.183`. See
`pikvm_lan_qualification_client_readiness_2026_10_09` in inventory. These are
dated candidates; refresh identities, addresses and routes before execution.
Neither route proves packet arrival, filter denial or outage-independent rescue.
The future PVE probe must use an authenticated memory-source envelope over
reviewed stdin without installing a workload or changing host settings. That
memory-source [adapter](qualification-client-envelope.py) validates a bounded
canonical envelope against its hardcoded source digest before compiling the
retained bytes. The primitive binds either its file reader or retained-byte
loader once and repeats source checks. Preparation loads the code without
dispatching the requested action. The remote SSH runner and its owning-controller
admission remain unimplemented. Plain `python3 -` cannot carry both a script and
an envelope on stdin; the future fixed transport must use isolated Python
`-I -S -B`, strict PVE identity and denied-only dispatch. It must reject transport,
source, schema or receipt failures separately from packet absence.

Keep each phase's filename, expected size/hash, client source and policy digest
in the same reviewed phase table. Receipts bind the runtime, client, controller,
phase, job, owned table handle, mount and guardian identities. A runtime or
policy change invalidates earlier qualification evidence. The historical
address and exact address-loss recovery/inverse procedure remain separate gates;
the historical hash alone cannot prove rescue reachability at `.251`.

## Fixed client protocol

The [client primitive](lan-qualification-client.py) has no endpoint,
filename or file-output arguments. Its public CLI cannot execute a network
probe. Future owning-controller calls perform only these fixed operations:

1. Read both synthetic files with octet RRQs and no options. Check exact bytes,
   lengths and hashes, sequential blocks, ACK destinations, and a server TID
   inside `51200–51207`. The 1,024-byte file requires an empty final DATA block;
   the 513-byte file requires a short final block. A hash match without a final
   short block is incomplete.
2. Observe valid ERROR responses to fixed missing-file, traversal and WRQ
   requests. Retain only bounded numeric error codes, never arbitrary messages.
   Send no DATA for the WRQ. Any ACK0, OACK or DATA response fails that check.
   Successful reads before and after, plus the owner's unchanged file-tree
   evidence, are required before accepting application rejection behavior.
3. From the denied candidate, send one fixed bounded probe to UDP 69 and each
   of `51200–51207`. A timeout is only an absence observation. Acceptance needs
   correlated arrival on PiKVM, an increase in the exact owned deny counter,
   and no data response for every destination port.

Use a fresh kernel-allocated client port for each operation and retain the
actual local endpoint, peer endpoint, timestamps, sends and received-packet
counts. Allowed reads have bounded retries under an immutable deadline and
packet/byte limits; correlate counters with actual sends, not a theoretical
packet total. Unexpected peer/TID, malformed packets, unrequested OACK, wrong
content, excessive duplicates and exhausted bounds fail the operation. The
client's final ACK send proves neither server completion nor full LAN acceptance;
the controller must correlate server evidence and cleanup.

Basic transfer and terminal-block behavior follow
[RFC 1350](https://datatracker.ietf.org/doc/html/rfc1350).
[RFC 2347](https://www.rfc-editor.org/info/rfc2347/) permits only requested
options in OACK; this client requests none and rejects OACK.

## Remaining ownership and execution gates

Canonical immutable phase profiles now bind payload size/hash, staging, firewall,
route destination, preflight and journal receipts. Equal caller-created profiles
are rejected; no module-global mutation selects a phase. The read-only launcher
requires an explicit `--phase qualification|historical|rescue` and compiles its
SHA-256-verified retained source bytes without a path-loader or bytecode cache.
All UDP sockets, including connected ones, participate in conflict preflight.
These local checks have not refreshed installed PiKVM acceptance. Add a
bounded ready/completion channel so the owner can run probes and request normal
cleanup before the deadline. Bind both the switch ledger and PiKVM pending owner;
a matching snapshot or caller-supplied boolean does not admit serving.

Read and retain raw owned firewall counters before/after each operation without
normalizing them out. Capture all UDP sockets, including connected sockets, to
reject port conflicts and unintended collateral filtering. Preserve existing
firewall policy. Installed read-only mount enforcement, service IDs, guardian
lifetime, permitted/denied traffic and cleanup must be observed on PiKVM.
Separate observed allowed transfer ports from full-range coverage; two file
reads do not prove every allocation in the eight-port range works.

Use the existing 120-second runtime bound and 23:00–04:00 Eastern exercise
hours. Qualifying synthetic serving changes no switch configuration. Actual
restore still needs the exercise night, maximum outage, offline kit, tested
address-loss bootstrap, excluded-path rescue, independent UDM procedure and
complete phase-specific post-restore checks. Do not import startup-config merely
to qualify the host. Local loopback tests and synthetic LAN reads cannot close
Task 7.2 or prove switch-originated download.

## Local verification — October 9

The fixed runtime/launcher phase implementation passed 77 host tests (one
root-only credential-drop skip) and 77 pinned-root tests with no skips, plus
Ruff formatting/lint, default mypy and independent Python/security reviews.
The new envelope and source-reader implementation passed 24 host and 24
pinned-image tests, static checks and Python 3.13 grammar checks. These are
local synthetic process and loopback checks, not an installed PVE/PiKVM run.
Private frozen source copies, exact commands, terminal logs and custody records
are referenced by the dated preparation observations in `inventory/network.yaml`.
Earlier failed fixture/import candidates remain separate evidence.

The cross-vendor consultation supported the retained-source loader with strict
pre-compile pinning. The loading origin/interface can be forged by a caller and
is not authentication; the adapter's hardcoded digest authenticates source bytes.
The future owner must bind both source pins, the phase policy and strict SSH
identity, require exit zero and complete fixed-port receipts, and correlate real
arrival/counters. No adapter or transport failure is packet-absence evidence.
