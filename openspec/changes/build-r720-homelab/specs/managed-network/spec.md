## ADDED Requirements

### Requirement: Recoverable network changes
Network automation SHALL begin from current Brocade and UniFi inventories, encrypted off-host configuration backups, proven read-only access, and a tested management rescue path.

#### Scenario: Network cutover planned
- **WHEN** a bond, VLAN, routing, firewall, or switch change is proposed
- **THEN** the exact controller/switch configuration and recovery route are verified before application and management reachability is tested afterward

### Requirement: Layered network ownership
Supported UniFi resources SHALL be imported into a separate OpenTofu state before managed application, while Brocade configuration SHALL be managed through a firmware-tested AAP execution path.

#### Scenario: Existing UniFi object adopted
- **WHEN** an existing UniFi object is placed under code ownership
- **THEN** its identity is imported and a no-change plan is obtained before any desired-state update

### Requirement: Protected remote administration
PVE and iDRAC SHALL have no reachable management service from the public internet. Remote administration SHALL use the selected private access paths. Acceptance SHALL test the required source, destination, protocol and port combinations from both permitted and denied networks, and SHALL verify effective WAN exposure and controller/switch/host state against the accepted design.

#### Scenario: Remote access acceptance
- **WHEN** remote administration is enabled
- **THEN** every required permitted connection succeeds, every required denied connection fails, and external probes confirm that PVE and iDRAC management services are not reachable from the public internet

#### Scenario: Segmented path is tested
- **WHEN** a routed VLAN or firewall boundary is accepted
- **THEN** its source/destination/protocol/port matrix has positive controls, expected allowed and denied results, current configuration read-back, and a verified management recovery path

#### Scenario: Public exposure is checked
- **WHEN** management isolation is accepted
- **THEN** current WAN address, gateway forwarding and firewall policy, upstream exposure controls, and external reachability results support the conclusion that PVE and iDRAC management services are not publicly reachable
