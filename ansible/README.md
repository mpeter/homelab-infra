# Ansible Automation Platform

This directory will become the AAP project source for playbooks, roles,
rulebooks, execution-environment definitions, inventories, and declarative AAP
platform configuration.

The general execution environment should pin the Dell OpenManage, Proxmox,
Red Hat system roles, and `ansible.platform` collections plus the OpenTofu and
OpenShift CLIs required by approved workflows.

Network automation uses separate job templates:

| Job | Mode | Result |
|---|---|---|
| Brocade audit | Read only | Model, firmware, inventory, port/VLAN state, and reachability artifact |
| Brocade backup | Read only | Timestamped encrypted running and startup configuration backup |
| Brocade preview | Read only | Rendered commands and expected state delta |
| Brocade apply | Write | One approved bounded change with a fresh pre-change backup |
| Brocade verify | Read only | Command read-back plus traffic-path assertions |
| Brocade rollback | Write | Restore the approved prior configuration through the rescue procedure |
| UniFi health and existing-backup inspection | Read only | API health, existing backup metadata, and drift signal for the OpenTofu workflow |
| UniFi recovery backup generation | Controller operation | Supported version-compatible backup export, encrypted off the controller; endpoint and identity capability must be tested |
| UniFi restore | Write | Approved recovery exercise with tested rescue access and restored read-back |

The archived `community.network` ICX collection must not be added to the general
execution environment. A Brocade-only image may pin it after a compatibility
test against the exact switch firmware. Prefer SSH keys, AAP credential types,
approval nodes for disruptive jobs, and artifacts that expose commands without
exposing credentials.

The [Brocade image candidate](execution-environments/brocade/README.md) has a
versioned Builder definition and an offline smoke test. Its temporary dedicated
read-only audit passed against the live switch on October 9. Its persistent
identity and current encrypted Drive artifact recovery are now verified; generic
write-capable workflows remain open. It is not the general execution environment.

The [read-only Brocade audit preparation](network-audit/README.md) provides a
fixed-command candidate with private capture and pre-transport identity/key gates.
The temporary live audit passed strict-key transport, own-credential enable and
complete bounded paging, then account removal restored the original baseline.
Its private configuration artifact helper provides encrypted local pack/verify.
Current operational network-configuration recovery from personal Drive is
verified; device restore remains a separate gate.

The [first bounded change-job contract](network-jobs/README.md) specifies unused-
port description preview/apply/verify/rollback. No port is selected and the
contract is not executable; syntax, write identity, guarded entrypoints, recovery
and live exercise remain open. Audit-account bootstrap is a separate workflow.

The [configuration backup preparation](../network/config-backup-preflight/README.md)
defines capture/restore acceptance and includes an offline synthetic encryption
rehearsal. It creates no live controller backup and does not satisfy Task 7.2.

## iDRAC7 management preparation

The [OpenManage candidate](idrac-preflight/README.md) pins the last collection
release explicitly supporting iDRAC7 and retains verified source/build/module
loading evidence. Its inventory backend, complete runtime and TLS bootstrap
remain unverified; no inventory/export job or general EE is admitted.

## Fedora development VM

`fedora-dev.yml` is laptop-runnable and keeps the guest reproducible before
unique development data is approved. Obtain the VM's DHCP address from the PVE
guest agent, then run a check before applying:

```sh
ansible-playbook -i '192.0.2.10,' ansible/fedora-dev.yml \
  --user mpeter --private-key ~/.ssh/id_ed25519 --become --check --diff
ansible-playbook -i '192.0.2.10,' ansible/fedora-dev.yml \
  --user mpeter --private-key ~/.ssh/id_ed25519 --become
```

Replace the example address with the live DHCP address. The playbook installs
and starts `qemu-guest-agent` and checks the service state. Keep unique data off
the VM until the group 5 remote-backup and restore gates pass.

The isolated [iDRAC7 image candidate](execution-environments/idrac/README.md)
passes offline driver, Runner and synthetic TLS checks. It is not published or
admitted for real inventory/export or AAP jobs.
