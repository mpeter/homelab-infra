# iDRAC7 OpenManage preparation

Task 7.7 preparation for the R720's iDRAC7 2.65.65.65. This is an offline
candidate, not an AAP execution environment or an admitted inventory/export job.
No playbook contacts the controller from this directory.

## Compatible collection boundary

`requirements.yml` pins `dellemc.openmanage` 7.6.1. Its official support statement
includes iDRAC7 firmware 2.63.60.62 and above. Version 8.0.0 drops iDRAC7; do not
select a newer collection merely because it installs. This legacy pin belongs
in an isolated iDRAC environment, not the Brocade or general AAP environment.

`source-lock.json` identifies the exact verified GitHub source archive and
repository commit. It is not a Galaxy distribution checksum. Before a build,
fetch that source archive with normal TLS, reject any size/hash mismatch, build
the collection in task-owned scratch, and install its resulting artifact into
a scoped collection path without implicit dependency installation. Do not
mistake a version-only Galaxy requirement for the verified artifact path.

## Verified offline preparation — October 9

The source archive matched its expected 713,479-byte size and SHA-256. The
installed workstation Ansible Core 2.21.4 built it and installed the resulting
collection only into temporary task-owned scratch. The actual generated
artifact and hashed receipts remain privately retained at
`inventory/local/openmanage-preparation-2026-10-09/`. Scratch and the completed
review session were removed afterward; no global collection was installed.

Both module documentation reads and imports of `idrac_redfish` and
`dellemc_idrac` succeeded under the current Python 3.14.7/Ansible runtime.
However, `HAS_OMSDK` was false. Helper import success is therefore not a working
inventory backend or verified compatibility of the full legacy dependency set.
The upstream runtime statement names Core 2.14.6/2.15 and Python lower bounds;
it does not establish a tested Python 3.14 runtime. No complete Python lock,
EE image, module execution or live job was accepted by that initial check.

| Operation | Module | Transport and documented requirements |
| --- | --- | --- |
| Inventory | `dellemc.openmanage.idrac_system_info` | HTTPS WS-Man; OMSDK >=1.2.488, Python >=3.9.6 |
| SCP export | `dellemc.openmanage.idrac_server_config_profile` | HTTPS Redfish; Python >=3.9.14, no OMSDK requirement in module docs |

Both module schemas default `validate_certs` to true and support PEM `ca_path`.
Source passes verification options into the respective transport. Keep
verification explicit in eventual jobs; do not use `validate_certs: false`.
An HTTPS-share warning option is not the client-to-iDRAC TLS control.

## Isolated dependency and transport proof — October 9

`requirements.in` records the candidate's direct constraints;
`requirements-py311.lock` pins all 23 resolved packages with artifact hashes for
Linux x86_64 / Python 3.11. The verified runtime used CPython 3.11.16, Core
2.15.13 and OMSDK 1.2.509. Install this lock with `--require-hashes` in an
isolated environment; its scope does not establish compatibility on another
Python version or platform. `source-lock.json` records its checksum.

The first dependency resolution selected PySNMP 7.1.30. Imports and connection
construction passed, but OMSDK's actual `sdkinfra.importPath()` driver loader
failed with `NameError: ObjectIdentity is not defined`. The candidate therefore
pins PySNMP 4.4.12, PySMI 0.3.4 and pyasn1 0.4.8. With those constraints, both
module imports, the OMSDK connection constructor and iDRAC driver discovery
passed. A second fresh environment installed the hash-enforced lock, reproduced
the exact package list and passed driver discovery. Upstream literal-comparison
SyntaxWarnings were retained; source was not patched to suppress them.

Actual WS-Man HTTP and Redfish helper requests against a synthetic TLS server
bound only to loopback passed six checks. Each transport accepted a trusted
certificate naming the endpoint and rejected both an untrusted certificate and
a trusted certificate with the wrong name. The rejected cases delivered zero
application requests. Verification stayed enabled; credentials were synthetic.
The listener closed and generated test keys were deleted. These transport
checks do not execute a real WS-Man inventory or SCP export or establish the
real controller's certificate identity.

Private failed and passing receipts, the test recipe, resolved lists and hashes
are retained under `inventory/local/openmanage-runtime-2026-10-09/` with modes
700/600. All four virtual environments and the owned tmux session were removed.
No global dependency installation or device change occurred. The candidate has
not yet been built into an execution environment or admitted for live jobs by
that virtual-environment check. A subsequent [image build and container
proof](../execution-environments/idrac/README.md) now passes offline acceptance;
registry publication, AAP admission and live controller gates remain open.

## Export contract and execution gaps — October 9

[export-contract.yml](export-contract.yml) records the exact inventory and local
SCP export parameters from the pinned collection. It is preparation data, not
a playbook. Its module names, required inputs and fixed choices were checked
against `ansible-doc --json` in the immutable local image with container
networking disabled. No module contacted iDRAC; live admission and execution
availability remain false. Endpoint, credential and CA placeholders must be
resolved only after identity and custody gates pass.

Source inspection found two execution hazards that a socket timeout or Ansible
check mode cannot address:

- SCP export advertises check-mode support but its export branch submits a job
  and writes the local file even under `--check`. It normally reports
  `changed: false`. Neither value proves absence of side effects.
- Local export waits for content even with `job_wait: false`. The Redfish helper
  polls every ten seconds while `TaskState` is `Running`, with no overall
  deadline; `timeout: 30` limits individual socket calls. Disabling `job_wait`
  therefore does not create a bounded submission-only path.

Before building a runnable executor, provide a supported phased operation that
records the controller's job reference privately before polling, enforces an
overall deadline, and reconciles an interrupted job before retrying. Stopping a
controller-side export is not established by stopping the client. Accept only
independently verified terminal job status, completion and the actual artifact;
the module's `retval`, `changed` or an HTTP success alone is insufficient. The
current module does not provide that admission contract by itself.

The local writer uses ordinary `open(path, "w")`: it can overwrite an existing
file or follow a symlink and does not create or protect the parent directory.
An eventual job needs its own trusted 0700 directory, umask 0077, a fresh
destination, verified 0600 output, and a private destination that survives the
EE job. Keep raw inventory, XML and full results private with task `no_log`;
only the password input is automatically redacted. `include_in_export: default`
does not request password hashes, but does not prove the XML has no secrets.
Encrypt retained artifacts under existing Group 7 configuration recovery
custody. These configuration exports are not Group 5 workload backup or restore
evidence.

These findings were checked in the verified source and built collection:
`idrac_server_config_profile.py` argument specification (818–858), local export
(667–726), export dispatch (887–891), and `idrac_redfish.py` polling (226–244).
The installed Enterprise license and documented firmware support do not replace
an actual exact-firmware export and recovery test.

## Submission-only helper candidate — October 9

The pinned `iDRACRedfishAPI.export_scp(job_wait=False)` implementation returns
its original response after one POST without polling or writing a file. This
is different from the Ansible module's local-export wrapper, which always
waits. An offline probe in the tested immutable image exercised the actual
helper with a synthetic transport: exact Default/XML/ALL payload, one submission,
available `Location` before polling, and no polling passed. A synthetic transport
timeout propagated without retry. Container networking was disabled; this did
not test HTTP, firmware acceptance or a real job. Hashed private receipts are in
`inventory/local/idrac-submission-proof-2026-10-09/`.

This exposes a candidate phased interface, not an admitted executor. It is a
collection implementation API with no established cross-version stability.
Its `IncludeInExport: Default` is top-level in the wire payload, whereas the
module option is lowercase `include_in_export: default`. Do not mix the two
argument schemas. Before adopting an adapter, address these additional findings:

- The helper constructor defaults certificate verification to false and proxy
  use to true. Supply explicit verified TLS settings and a deliberate proxy
  policy; the module's safe TLS default does not carry into direct construction.
- `OpenURLResponse.success` uses a bitwise comparison expression that returns
  true for synthetic 400, 401 and 500 responses. The actual wrapper probe
  reproduced this. Require exact numeric statuses; transport HTTP errors may
  already raise, so the predicate defect does not prove real failures reach it.
- Task references are not validated by the helper, and redirects are configured
  as `all`. A future transport must reject redirects and validate the returned
  reference against the verified origin and expected task path before storing
  or using it. Do not feed arbitrary or absolute references into URL concatenation.
- A submission timeout is an unknown outcome, not proof no job exists. Record
  the attempt before submission and reconcile with the controller before retry.
  A received job reference must be persisted privately before bounded polling.

Source locations are `idrac_redfish.py` response wrapper (62–93), constructor
and transport (99–189), and export (265–310). Optional session creation and
cleanup add separate credential/custody requirements; no new session behavior
or helper transport override has been selected or implemented here. Trusted
identity, exact firmware response/content, private job persistence, deadline and
interruption behavior, artifact validation and recovery acceptance remain open.

## Phased executor direction — October 9

A read-only cross-vendor design consultation recommended holding live executor
implementation while preparing independent coordination, then using native
`ansible.builtin.uri` tasks. This preparation adopts that transport direction,
rather than overriding the collection's private helper. The helper remains a
payload/source reference. No executor or controller action is admitted.

The actual Core 2.15.13 URI module in the tested image exposes the required TLS,
proxy, redirect and numeric status controls. A subsequent real synthetic
loopback TLS probe passed five cases: trusted 202 with a lowercase absolute
`location` result, rejected 302 without following it, rejected 500 under exact
`status_code: [202]`, and rejection of untrusted and trusted wrong-name
certificates before application requests. There were three application requests,
zero redirected requests, and zero for each TLS-negative case. An additional
actual check-mode probe skipped before requesting. This is module/transport
capability, not real controller behavior. Hashed private receipts and recipe are
in `inventory/local/idrac-uri-proof-2026-10-09/`.

An eventual task must explicitly set `validate_certs: true`, accepted `ca_path`,
`use_proxy: false`, `use_netrc: false`, `follow_redirects: none`, approved numeric
statuses and private `no_log`; header restrictions provide additional protection.
The URI module normalizes relative Location values to absolute URLs, and can
preserve a foreign absolute Location. Every returned reference still needs
origin and expected path validation before use. Native URI check-mode skipping
does not make a skipped export a successful job or artifact.

The existing Brocade ledger's ordered private writes, fsync and ambiguity rules
provide a pattern, but its class is device-specific. This work does not refactor
or reuse it as an iDRAC executor. Ordinary Ansible file/copy tasks do not prove
the required exclusive creation, no-symlink handling, inode checks or directory
fsync; a task-local lock does not span later URI tasks. A persisted UTC deadline
must survive resumption and must bound individual calls and polling, not just
set a new `until/retries` loop on each run.

A "none found" job-list observation is not yet accepted reconciliation evidence:
firmware visibility, retention and completeness must first be established. Do
not clear an ambiguous submission or retry solely because a list is empty.
Exact action discovery, expected task collection, final state/content rules,
durable destination/UID mapping and actual identity remain live gates. No default
task path or public recovery acceptance is inferred from the synthetic probe.

[export_reference.py](export_reference.py) implements only the independent
reference and persisted-deadline checks. `validate_reference` requires a supplied
HTTPS origin and a literal expected task collection, accepts an exact-origin
absolute reference or a root-relative path, and returns one literal task path.
It rejects foreign authorities, credentials, controls, whitespace, escapes,
query/fragment, traversal and extra path segments. The expected collection has
no default; callers must obtain it from accepted firmware evidence.
`remaining_seconds` consumes an existing absolute UTC deadline and rejects
invalid or expired values without creating or extending one. These functions
do not verify endpoint identity, persist a record, lock an operation, cap a
socket call or authorize execution. Clock integrity and durable journal custody
remain prerequisites for their eventual use.

The [focused tests](test_export_reference.py) pass under the workstation runtime
and Python 3.11 with warnings treated as errors, including hostile references
and expiration across resume. Python 3.14 accepts ISO hour 24 where 3.11 rejects
it; explicit timestamp syntax now rejects that rollover in both runtimes.
Validation is local only; no job, artifact or recovery was accepted.

## Private intent and job custody

[export_journal.py](export_journal.py) provides local preparation for ordered
intent and job-reference records. It has no network or execution interface.
The caller must supply an accepted, preexisting private parent outside the
checkout and bindings for the contract, image and endpoint-identity digests.
No actual storage root, container UID mapping or live identity is adopted by
this library.

Within that parent, `locked_journal` coordinates the fixed
`idrac-export-journal` child using a nonblocking file lock. `begin` writes an
exclusive private intent before the caller could submit; `record_job` writes
the validated normalized reference before the caller could poll. Record writes
and containing directories are fsynced. Loading checks canonical JSON, exact
schema/binding, ownership, modes, links and record identity. Custody changes or
failed durability stop the current context. The supported coordination boundary
is one host using the same preserved, accepted parent; alternate roots and
other hosts are not coordinated.

State is `empty`, `submission_unknown` or `job_recorded`. Any existing intent
blocks another `begin`, including an expired intent without a job reference.
An expired deadline can still retain a late returned reference for inspection,
but `remaining` rejects further work. A new context consumes the original
deadline; resumption cannot extend it. There is deliberately no clear, finish,
retry or reconciliation operation while firmware reconciliation evidence is
undefined. The caller must preserve the directory and records between runs.

This establishes local custody behavior only. It does not prove that a POST
was sent or accepted, that a recorded job belongs to the controller response,
that polling is bounded, or that an export artifact or recovery is valid.
Future integration still needs accepted persistent EE storage/UID mapping and
the real firmware and transport gates below. Use no actual export or controller
call to test the local library.

The combined [reference](test_export_reference.py) and [journal](test_export_journal.py)
tests pass with warnings treated as errors under Python 3.11 and the workstation
runtime: 31 tests, including restart ambiguity, process lock contention, custody
changes, malformed records and injected write/fsync failures. Python and security
reviews passed for the checked source hashes. An earliest-date round-trip defect
found in review was corrected by separating UTC parsing from expiry checking.
This does not establish real EE mount durability or controller integration.

## Disposable container-mount rehearsal — October 9

The exact reviewed journal/reference sources passed a rehearsal in three
separate runs of the tested immutable image. Networking stayed disabled; the
root filesystem was read-only, capabilities were dropped, and new privileges
were prohibited. Only task-owned scratch was mounted or relabeled for SELinux.
The read-only source mount preserved repository layout at
`/opt/homelab/ansible/idrac-preflight`; private custody used a separate mount.
Rootless `--userns=keep-id:uid=65534,gid=65534` mapped the host user's UID/GID
1000 to the image's 65534, preserving 0700 directories and 0600 single-link files.

The first container saved intent. The next reloaded it, rejected another begin,
and saved a normalized synthetic job reference. The third reloaded the job and
rejected a new begin, duplicate job and expired remaining time: four rejection
checks in total. Original intent bytes/deadline and final job bytes stayed
unchanged. Hashes, ownership and modes matched on both sides of the mount.
Private `inventory/local/idrac-custody-mount-proof-2026-10-09/` retains the exact
recipe, invocation/inspection records, source and record snapshots, results and
manifest. The three owned containers, tmux session and scratch were removed.

This proves same-host custody across orderly container restarts with a disposable
mapped mount. It does not adopt a real journal root, prove AAP storage/UID
integration or crash/power-loss durability, contact a controller, establish
reconciliation, or admit execution. The default-UID negative case was not run;
the positive result depends on the explicit mapping. Those limits remain live
integration gates, alongside identity, exact firmware and recovery acceptance.

## Remaining implementation and live gates

1. Preserve the tested local image identity and candidate inputs. AAP admission
   still needs an accepted immutable published image and actual integration
   proof; the completed offline container checks do not satisfy those gates.
2. Resolve controller TLS identity and a matching endpoint name before HTTPS
   credentials or export. The current leaf is self-signed and does not name
   the IP or planned management name. A CA file alone cannot fix those name
   mismatches. Strict SSH certificate metadata corroboration is not an exact
   certificate fingerprint or HTTPS acceptance.
3. Resolve the bootstrap dependency: the accepted OpenManage inventory/SCP
   export precedes certificate writes, while its HTTPS transport needs trusted
   identity. No relay, alternate owner, validation bypass or certificate write
   is selected by this candidate. Evaluate supported bootstrap paths before
   inventing a new trust component.
4. Verify the exact firmware's Redfish SCP action and license/transfer behavior.
   Prepare export-only settings and protected local destination under the
   existing encrypted configuration recovery custody. Do not request import,
   clone/replace behavior or password-hash inclusion from a preparation job.
   Implement the bounded job-reference/deadline/reconciliation path described
   above before enabling execution; do not run the export in check mode.
5. Run the accepted real inventory/export, verify the actual artifact and
   recovery path, and only then admit a bounded certificate install/reset with
   independent rescue and served-certificate read-back. Task 8.3's AAP workflow
   and Group 5's workload-backup/receiver/restore gates remain separate and open.

## Sources

- [7.6.1 support and prerequisites](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/README.md)
- [8.0.0 removal of iDRAC7 support](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v8.0.0/CHANGELOG.rst)
- [Pinned inventory module](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/plugins/modules/idrac_system_info.py)
- [Pinned SCP module](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/plugins/modules/idrac_server_config_profile.py)
- [WS-Man helper](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/plugins/module_utils/dellemc_idrac.py)
- [Redfish helper](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/plugins/module_utils/idrac_redfish.py)
- [PySNMP 4.4.12 distribution metadata](https://pypi.org/pypi/pysnmp/4.4.12/json)
- [PySMI 0.3.4 distribution metadata](https://pypi.org/pypi/pysmi/0.3.4/json)
- [pyasn1 0.4.8 distribution metadata](https://pypi.org/pypi/pyasn1/0.4.8/json)

## Authenticated managed-client read — October 11

A fixed actual `GET /redfish/v1/Systems/System.Embedded.1` through OpenManage
7.6.1's `iDRACRedfishAPI.invoke_request` passed HTTP 200 in the qualified
immutable `d48ac89740a6d4e2844d6903e2fdbe4261fcdc9e5bb1c65a60ab7fff63d19b36`
execution environment. The actual helper connection verified the management
hostname, selected issuance leaf, ordinary roots and terminal root, with
partial-chain trust disabled and current issuance intermediates supplied by the
client under ADR 0019. Basic authentication used the existing private credential
without creating a session or changing configuration.

The supported helper header `headers={"Accept-Encoding": "gzip"}` is required
on this firmware; Ansible's native response handling decompresses it. The first
request without that header timed out waiting for HTTP and remains failed.
The corrected response identifies the PowerEdge R720, power On, and health
Critical. That health value is an observation, not hardware-health acceptance.
The receipt is `idrac_authenticated_openmanage_read_2026_10_11` in inventory.
This qualifies the bounded read with its private chain adapter; AAP deployment,
SCP export through the new trust path, and certificate lifecycle remain separate.
