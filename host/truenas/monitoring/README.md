# NAS certificate monitor v1

This targets TrueNAS 25.10.7. The corrected monitor source is installed. Native
timestamp and TLS/mail qualification, normal operation, synthetic warning/failure
Gmail delivery, and two actual scheduled runs passed. Cron entry 4 is enabled.
Post-enable configuration and pool-script recovery passed independent Drive download and key recovery on October 11. Native TrueNAS
retains ownership of ACME renewal; this monitor never renews, orders, selects,
or exports a certificate.

The installed renewal job runs daily. Failed or aborted
`certificate.renew_certs` jobs are global failures, not proof that the GUI
certificate failed. A successful job can still leave the old served certificate
when an attachment reload fails. The monitor therefore checks the served leaf
against the current selected production certificate independently, using the
system CA store and the exact DNS name `nas01.lab.kcd.one`.

The additional warning threshold is 21 days, matching the existing PVE monitor
policy; critical is 7 days. Native NAS `renew_days=10` remains unchanged. The
owned native NOTICE Mail route already has actual Gmail delivery evidence;
that synthetic evidence does not establish a native renewal-failure trigger.
This monitor uses its own explicit verified SMTP SSL context and reads the
existing limited SMTP token from `mail.config` into memory only.

## Durable observations

Every 15 minutes, the monitor reads the complete public job projection without
filtering or pagination. It accepts queues larger than 1,000. A completed,
nontransient job identity (ID, method, start time) anchors the next observation.
Native job dates may be timezone-aware ISO strings or one-key `$date` objects
containing integer milliseconds. The parser converts dates for elapsed-time
checks while retaining the original start value in each job identity.

State records the current high-water ID, largest ID ever observed, active
renewal identities, delivered failure identities, health, and gap reasons.
Missing/reused anchors, regressed IDs, disappearing pending renewals, and
intervals exceeding 30 minutes produce a continuity-gap warning. After accepted
delivery, the current observations become an explicitly fresh baseline. This
does not claim that lost history was recovered. An absent completed anchor also
produces a warning. A repeated unchanged gap is suppressed.

Only public observations enter state. SMTP login follows successful CA/name TLS
verification. Recipient rejection or collection failure exits nonzero. Alert
state is atomically committed only after all required messages are accepted by
the recipient's SMTP server. Mail acceptance does not itself prove Gmail inbox
delivery. An interrupted run can repeat a message; it cannot mark an undelivered
message as delivered.

## Fixed deployment and acceptance

The installed schema evidence is the private
`truenas-monitor-native-schema-design-v2-20261011` receipt. It advertises
`filesystem.mkdir`, uploadable `filesystem.put`, and native cron
create/query/update/run/delete. No filesystem-delete API is assumed.

1. Capture fresh selected certificate 5, normal DNS/CA/leaf identity, public
   services/VM/pool/alerts, accepted mail configuration and native route, and
   complete public jobs. Qualify local `midclt` timestamp serialization against
   `timestamp()` before installation. Reject path or cron collisions with
   `deployment.admission()`.
2. Use native `filesystem.mkdir` with mode `700` for
   `/mnt/tank/kcd_nas_cert_monitor_v1`, then native uploadable `filesystem.put`
   for reviewed `monitor.py` with mode `600`. Create exactly one disabled cron
   from `deployment.desired()`: root, `python3 -I` with the fixed script path,
   minute `*/15`, other schedule fields `*`, stdout suppressed, stderr enabled.
   Record each actual native intent/result without retrying an unknown result.
3. Upload `ownership.json` mode `600` with exactly `version: 1`, actual
   `script_sha256`, actual `cron_id`, and `recipient` (the address in
   `inventory/local/operator.json`, which is git-ignored; the monitor reads it
   only from this marker and refuses to run or send mail without it). Read back source bytes, metadata,
   marker, and disabled cron. No script/state directory may be a symlink;
   files are root owned, regular, single linked and mode `600`.
4. Run the disabled native cron once via `cronjob.run(id, false)` and reconcile
   its same native job. Bind root-directory/file metadata and actual complete
   job serialization. Then, while disabled, temporarily set the same recorded cron command to
   append `--test-expiry-warning` and then `--test-renewal-failure`, running
   each through `cronjob.run(id, false)`. These fixed modes exercise the actual
   `transition()`/`smtp()` path with explicitly synthetic public fixtures,
   require healthy real TLS, and never advance live state. Require actual Gmail
   correlation and retain each intent/result.
   The source-bound acceptance caller completed these checks on 2026-10-11.
5. Restore the fixed normal cron command and enable only after those checks.
   Require two independently observed healthy scheduled runs, unchanged
   selected/served leaf and services, and no unresolved gap. Do not force
   production renewal or expiry to test notification delivery.
6. Refresh native encrypted configuration custody and independent Drive recovery
   after enabling the cron. The pool script and public state are **not** included
   by native `config.save`: retain the reviewed source, ownership marker and
   recovery/deployment packet separately. Verify actual restore scope honestly.

## Installation observation — 2026-10-11

The first bootstrap left native cron entry 4 disabled. Read-back after the stopped
bootstrap confirmed its original inert command, with no monitor installation
accepted. The installed 25.10.7 API uses a 1,024-character string limit for the
cron command; the attempted ASCII bootstrap command was 64,939 characters.
Installed API source explains the validation rejection, although the original
caller suppressed the raw RPC error. Its intent is retained and must not be
replayed.

A subsequent supported multipart installation completed initialization and both
uploads. Native install-and-qualify job 21823 failed after installing the source:
`midclt` returned job dates as `{"$date": integer_milliseconds}`, while the first
parser expected strings. Read-only diagnosis found only the exact monitor and
ownership marker, without qualification or state; cron 4 remained disabled on
the qualification command. The parser correction passed 53 focused tests and
independent review. Its guarded source replacement completed at 06:15 UTC. Native jobs 21871
and 21873 qualified the dates and normal TLS/mail; job 21879 activated the
reviewed source and ownership marker. Read-back matched the installed bytes,
qualification and file manifest. The normal command was restored with cron 4
still disabled. This does not establish notification or scheduler acceptance.

The later normal job and both fixed synthetic notification tests succeeded;
actual Gmail messages matched the warning and failure bodies. Cron 4 was enabled
at 06:38 UTC. Source-bound read-only observations accepted its actual 06:45 and
07:00 scheduled runs, with healthy checkpoints and unchanged certificate/service
identity. No manual cron run followed enablement. Native ACME renewal was not
forced, so a real renewal or expiry event remains untested. At 08:08 UTC on
October 11, the post-enable native configuration and separate pool-script
recovery packet passed personal Drive download and independent-key decryption.
Every outer and nested native member matched; the bundle includes the three
owned pool files, enabled cron 4 and deployment evidence, excluding the empty
runtime lock. This verifies configuration-file recovery, while controller
restore and the remaining task 7.7 acceptance are still open. See the dated
custody observation in `inventory/network.yaml`.

Use the supported file-upload path above and short native cron commands for
installation and qualification. Check every generated cron command against the
installed limit before dispatch. A disabled entry alone does not establish
source installation, notification delivery, or scheduled monitoring.

## Rollback

Query and pin the actual recorded cron and current public file manifest. Disable
only the exact recorded job using `deployment.owned_job()`, then confirm no
WAITING/RUNNING `cronjob.run` for that ID and no script lock holder. Run
`deployment.rollback_files()` through a qualified root-local execution path,
passing the approved current manifest and exact disabled job. It rechecks the
manifest after acquiring the runtime lock and removes only the four known
files and empty directory. Any unknown file or changed state stops cleanup.
Then delete only the recorded cron ID, and verify absence. The native root-local
rollback invocation adapter remains to be qualified; there is no invented
middleware file-delete method. Preserve unknown dispatches and reconcile them
read-only.

## Offline verification

```sh
python3 -m pytest -q host/truenas/monitoring/test_monitor.py
ruff check host/truenas/monitoring
ruff format --check host/truenas/monitoring
mypy --check-untyped-defs host/truenas/monitoring/monitor.py host/truenas/monitoring/deployment.py
```

## Recipient no longer in the source

The notification recipient is read at run time from `ownership.json`
(`recipient`), not hardcoded; its source is the private, git-ignored
`inventory/local/operator.json` (`{"email": "..."}`). The copy installed on the
NAS before this change still has the literal address and a three-key marker, so
redeploying `monitor.py` together with a four-key `ownership.json` is required
before source and live bytes match again. The new source rejects the old
marker. No live action was taken for this change.
