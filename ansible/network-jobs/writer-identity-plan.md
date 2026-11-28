# Temporary Brocade writer exercise

Prepared for Task 7.4; no writer account has been created. The target is
`192.168.0.251`, ICX6610-48P, FastIron `08.0.30uT7f3`. The first exercise changes
only the description of selected port `1/1/47` to
`homelab-description-exercise`, then removes it. Nothing is persisted.

`homelab_audit` remains read-only. A separate temporary `homelab_writer` performs
the description and inverse; root performs only separately guarded account
bootstrap/removal and rescue. Propose local privilege level **4**: the vendor
08.0.30 security guide defines it as Port Configuration, including interface
configuration rather than global settings. This is broader than a single
description and is not a per-port authorization boundary. Verify effective
allowed/denied commands on this firmware before admitting its bootstrap. Do not
assume a local privilege level enforces description-only access. Do not change
AAA, existing users, command privileges or SSH keys to make the exercise pass.

The existing [job contract](brocade-port-description.yaml) still governs live
admission. Code and synthetic channel tests may be implemented while its
recovery gates remain open. A successful help query is evidence of an argument
surface, not a successful write or rollback.

## State and execution order

1. Verify the original full state **E**: matching running/startup, current audit
   capture, strict accepted pin, model/release, unused-port evidence, recovered
   encrypted baseline, approved window and responsive privileged serial rescue.
   Hold the existing per-switch lock throughout the whole exercise and exclude
   every other mutating path, including the older audit bootstrap. The older
   audit bootstrap now acquires this lock and rejects pending state at its
   mutating CLI boundary; trusted direct library callers still own their guard.
2. Record durable private bootstrap intent before creating only the temporary
   writer. Verify **Ew** differs from E by exactly that account line, while
   startup remains E. Independently authenticate as the writer with its own
   credential. Do not persist Ew or use it as a stable operational preview.
3. Record description intent before sending the fixed leaf command once.
   Independently collect the complete result through the audit identity.
   Recognize only the selected interface header and desired description as a
   contiguous insertion into Ew, with at most one specified separator. Removing
   that insertion must reproduce every original line in the original order.
   Startup must still equal E. Record actual position and full hashes; the
   draft's predicted placement is a diagnostic hypothesis.
4. If fresh full state equals the recognized result, record inverse intent and
   send the fixed inverse once. Require exact running Ew and startup E. An empty
   residual interface stanza fails this check; do not normalize it away.
5. Remove only the temporary writer after proving the expected account-only
   state. Require exact final running=startup=E, fresh audit/root access and the
   recorded management/rescue checks. Write a durable final receipt before
   clearing pending state. Only this complete cycle can establish acceptance.

Readback uncertainty, unrelated changes, lost transport or ambiguous command
delivery stop further writes. No retry, blind inverse, full configuration paste,
save or reload is part of this exercise. A disruptive rescue action requires its
separate prepared recovery path. Preserve all failed attempts and pending state.

## Remaining implementation and admission

- Verify effective writer privilege and account syntax against this firmware
  before admitting live bootstrap/removal. The fixed account transport and its
  failure tests are implemented; no account has been created.
- Use the reviewed operation-specific ledger and exercise orchestrator under
  the canonical `brocade-persistence-ledger/lock` and
  `pending.json`. Every operational caller must adopt the same stable runtime
  parent; local flock does not exclude another host or an alternate root.
- Bind actual source, image, target, baseline, desired state and capture hashes
  to the exercise. Private digest bindings do not independently authenticate an
  operator decision or prove a live observation.
- Supply operational admission and a CLI for the implemented transport adapter
  and orchestrator, with fresh independent verification. Complete the contract's
  rescue/recovery prerequisites before live admission.
- Keep generic preview admission, observed serialization, dedicated identity,
  description/inverse acceptance, actual device restore and Task 7.4 completion
  as separate evidence claims. AAP registration follows Task 8.2.

No Group 5 workload backup, receiver, restore or promotion is performed here.

## Source for the proposed privilege

The vendor-authored [FastIron 08.0.30 Security Configuration Guide](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-securityguide.pdf),
management privilege levels and local user accounts (printed pages 36–43), lists
level 4 for port configuration and the local username privilege syntax. This
supports the proposed identity design; effective privileges and exact behavior
on `08.0.30uT7f3` remain live acceptance checks.
