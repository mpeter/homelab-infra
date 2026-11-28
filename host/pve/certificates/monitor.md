# Served management certificate monitor

The monitor supplements the installed native `pve-daily-update.timer` / `pveupdate`
ACME renewal path. It never orders or renews a certificate. Native renewal starts
within 30 days of expiry; the monitor warning starts at 21 days, allowing nine
days of native renewal attempts before the expiry warning.

A single fifteen-minute timer checks normal management DNS and HTTPS on
`pve01.lab.kcd.one:8006`, using the host's normal CA store, verified chain and
hostname, exact single DNS SAN, and expiry. The same invocation reads recent
completed native `acmerenew` task results. An invalid or unreachable served TLS
endpoint is an alert condition, not permission to disable certificate checking.

Health transitions produce alert/recovery events; repeated unchanged health is
quiet. Each newly observed failed renewal task produces one event. Delivery
failure raises an error and prevents state advancement, so the next check retries.
A successful native notification dispatch proves submission only; actual mailbox
receipt remains required. An unavailable task read or damaged saved state must
fail the service visibly rather than accepting incomplete evidence.

The notification route is owned by `host/pve/manage-notifications.sh`. Preserve
`mail-to-root` and the configured `cloudflare-email` target. The installed
`PVE::Notify::notify` event interface uses the monitor's three
custom templates in `/etc/pve/notification-templates/default`. Native Rust bus
`send` suppresses endpoint errors, so the child process captures its logger:
it requires the source-supported success message for the existing Cloudflare SMTP target,
rejects errors and missing evidence, and saves state only after acceptance.
This proves SMTP submission, not arrival at the mailbox. Native local-sendmail
logs do not prove its child accepted delivery; `mail-to-root` remains in the
existing route and is not counted as delivery acceptance. The service uses
`ProtectSystem=full` so the unchanged local-mail route can access its spool. `PVE_LOG=info`
contains no credentials. Event data travels on stdin; endpoint secrets remain
inside the existing native notification configuration.

Installed library SHA256 and public Perl source hashes are pinned in
`monitor_pins.json` and checked before each run. Package upgrades require a
reviewed pin refresh; drift fails visibly. The installed non-send module probe
confirmed stderr logging capability. The deployed synthetic events subsequently
confirmed success-message formatting and actual mailbox delivery. No native notification code is
patched. Official source links and observed package versions are listed below.

Task reads use the installed `/nodes/pve/tasks` archive API, exact `acmerenew`
type filter, and a seven-day window. A result containing 100 rows is rejected
as potentially truncated. Each invocation checks TLS, including after a failure.
Failure dedup expires when a task leaves the seven-day read window. Task archive
retention and outages beyond seven days limit historical detection; the service
fails on missing archives or malformed results after still checking TLS and
submitting any TLS transition. It retains the previous combined state on task
collection failure, so an alert may repeat until collection recovers.

Owned paths:

- `/usr/local/lib/pve-certificate-monitor/monitor.py` and its native dispatch helper
- `/etc/systemd/system/pve-certificate-monitor.service`
- `/etc/systemd/system/pve-certificate-monitor.timer`
- `/var/lib/pve-certificate-monitor` (root-only monitor state and ownership marker)

Installer preflight rejects existing unowned or modified paths and binds the
installed native dispatch source hashes. Check compares exact installed
source/unit files and enabled/active timer read-back. Rollback first proves
exact owned files and known state members, disables the timer, stops the service,
removes only those paths, and reloads systemd; it does not alter certificates,
native renewal, notification routes or ACME account/plugin state.

Preparation commands (run the host commands only after reviewed deployment):

```sh
python3 host/pve/certificates/monitor_manage.py preview
python3 host/pve/certificates/monitor_manage.py apply
python3 host/pve/certificates/monitor_manage.py check
python3 host/pve/certificates/monitor_manage.py rollback
```

Transfer the complete reviewed `monitor*` source closure. Apply verifies current
normal TLS and the unchanged active native daily renewal timer before enabling
this monitor. It changes only its eight files, state directory and new timer.
If an interrupted install leaves a partial source set, stop and inspect it;
there is no automatic overwrite/recovery mode. Shared template parent directories
remain after rollback. PMXCFS owns template file modes; apply does not chmod
those files. `check` does not send an event.

Live acceptance observed on 2026-10-11 UTC:

- Exact-source installation/check passed; the timer is enabled and active with
  the first scheduled check due at 02:15 UTC. The native daily renewal timer
  remains enabled and active.
- The actual deployed service ran twice successfully at 02:07 and 02:09 UTC,
  reporting healthy normal TLS and zero recent failed renewal tasks.
- Synthetic warning and failed-renewal transitions exercised the actual native
  SMTP gate in transient units using the reviewed service's sandbox properties.
  Their messages were received in the configured personal mailbox at 02:08 UTC,
  with exact tokens, bodies, sender, recipient and subject verified, and
  DKIM/SPF/DMARC passing. Private delivery receipts remain outside Git.
- Both synthetic events and the repeated healthy run preserved real dedup state
  SHA256 `2529f1714585e32d3c994b31b7bb09403fe5fd191d6b44194431f4d4ccef5f8b`.
  The temporary host source staging directory was removed after exact ownership
  checks. The installed library contains exactly its three expected members.

The first apply stopped before enabling the timer because PMXCFS rejects chmod.
Only byte-proven owned partial files were removed; shared template directories
were preserved. The corrected installer passed review and the fixture now
simulates this filesystem constraint.

No real renewal failure, expired production certificate or forced production
renewal was induced. Thirteen offline tests cover those conditions, recovery,
dedup, archive failure still alerting TLS without state advance, native error
log propagation, and installation/rollback ownership. The live receipts establish
monitor delivery; future due-window renewal remains the native issuer's job.

Focused source checks:

```sh
python3 -m unittest discover -s host/pve/certificates -p monitor_test.py
ruff check host/pve/certificates/monitor*.py
ruff format --check host/pve/certificates/monitor*.py
mypy --strict host/pve/certificates/monitor.py host/pve/certificates/monitor_manage.py host/pve/certificates/monitor_test.py
```

Source evidence: installed Notify 9.1.5, proxmox-rs 0.4.1 and pve-rs 0.15.3.
The installed library contains the matching native logger and bus receipt
strings. The package-version commit confirms the binding and logger initializer:
[Proxmox Perl/Rust bindings](https://git.proxmox.com/?p=proxmox-perl-rs.git;a=tree;hb=c6b798f72a7e9f1063d75b144835d63781006ef4).
The native bus logs endpoint errors instead of returning them:
[Proxmox notification bus](https://git.proxmox.com/?p=proxmox.git;a=blob;f=proxmox-notify/src/lib.rs;hb=10a8526d88f3462e7311c1b4c2b9a38ac3280afc).
The installed documentation, rather than a guessed path, specifies template
naming and overrides. The public upstream source and installed library strings
support the dispatch contract; the live synthetic events passed its
installed-runtime acceptance gate.
