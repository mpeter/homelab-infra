variable "enable_lab_firewall_policies" {
  description = "Prepare the known partial firewall table in existing empty zones; this does not authorize network attachment or complete segmentation."
  type        = bool
  default     = false

  validation {
    condition     = !var.enable_lab_firewall_policies || (var.enable_lab_firewall_zones && !var.enable_lab_segmentation)
    error_message = "Policy preparation requires existing lab zones enabled and segmentation disabled."
  }
}

locals {
  # October 11 empty-zone read-back; the gate checks IDs and empty membership.
  lab_policy_zone_ids = {
    internal    = "6882db3358c4e952bbf32ae5"
    external    = "6882db3358c4e952bbf32ae6"
    management  = "6acb364c6944bec33c97920a"
    development = "6acb364c6944bec33c979212"
    openshift   = "6acb364c6944bec33c97920d"
    services    = "6acb364c6944bec33c97920f"
  }
  lab_policy_endpoint = {
    matching_target         = "ANY"
    network_ids             = []
    client_macs             = []
    ips                     = []
    web_domains             = []
    regions                 = []
    port                    = null
    port_matching_type      = "ANY"
    port_group_id           = ""
    ip_group_id             = ""
    match_opposite_ips      = false
    match_opposite_networks = false
    match_opposite_ports    = false
    match_mac               = false
  }
  lab_admin_services = {
    pve-https   = { ip = "10.72.10.10/32", port = "8006" }
    pve-ssh     = { ip = "10.72.10.10/32", port = "22" }
    idrac-https = { ip = "10.72.10.11/32", port = "443" }
    idrac-ssh   = { ip = "10.72.10.11/32", port = "22" }
    nas-https   = { ip = "10.72.10.12/32", port = "443" }
  }
  lab_policy_forward = merge(
    { for key, service in local.lab_admin_services : "admin-${key}" => {
      source = merge(local.lab_policy_endpoint, {
        zone_id = local.lab_policy_zone_ids.internal, matching_target = "IP", ips = ["192.168.0.183/32"]
      })
      destination = merge(local.lab_policy_endpoint, {
        zone_id = local.lab_policy_zone_ids.management, matching_target = "IP", ips = [service.ip],
        port    = service.port, port_matching_type = "SPECIFIC"
      })
    } },
    { household-smb = {
      source = merge(local.lab_policy_endpoint, {
        zone_id = local.lab_policy_zone_ids.internal, matching_target = "NETWORK", network_ids = ["6608147212525308ab412e6e"]
      })
      destination = merge(local.lab_policy_endpoint, {
        zone_id = local.lab_policy_zone_ids.services, matching_target = "IP", ips = ["10.72.40.10/32"],
        port    = "445", port_matching_type = "SPECIFIC"
      })
    } }
  )
  lab_policy_denies = merge(
    { for pair in setproduct(keys(local.lab_routed_networks), keys(local.lab_routed_networks)) :
      "deny-${pair[0]}-to-${pair[1]}" => { source = pair[0], destination = pair[1] } if pair[0] != pair[1]
    },
    {
      deny-internal-to-management = { source = "internal", destination = "management" }
      deny-openshift-to-external  = { source = "openshift", destination = "external" }
    }
  )
  # Known partial table: Gateway, other egress and named VPN paths are pending.
  lab_firewall_policies = merge(
    { for key, rule in local.lab_policy_forward : key => merge(rule, {
      action = "ALLOW", protocol = "tcp", ip_version = "IPV4", connection_state_type = "ALL", connection_states = []
    }) },
    { for key, rule in local.lab_policy_forward : "${key}-return" => {
      source                = rule.destination, destination = rule.source,
      action                = "ALLOW", protocol = "tcp", ip_version = "IPV4",
      connection_state_type = "CUSTOM", connection_states = ["ESTABLISHED", "RELATED"]
    } },
    { for key, rule in local.lab_policy_denies : key => {
      source      = merge(local.lab_policy_endpoint, { zone_id = local.lab_policy_zone_ids[rule.source] })
      destination = merge(local.lab_policy_endpoint, { zone_id = local.lab_policy_zone_ids[rule.destination] })
      action      = "BLOCK", protocol = "all", ip_version = "BOTH", connection_state_type = "ALL", connection_states = []
    } }
  )
}

resource "unifi_firewall_policy" "lab" {
  for_each = var.enable_lab_firewall_policies ? local.lab_firewall_policies : {}

  site                    = "default"
  name                    = "lab-${each.key}"
  action                  = each.value.action
  enabled                 = true
  protocol                = each.value.protocol
  ip_version              = each.value.ip_version
  connection_state_type   = each.value.connection_state_type
  connection_states       = each.value.connection_states
  create_allow_respond    = false
  match_opposite_protocol = false
  description             = ""
  logging                 = false
  source                  = each.value.source
  destination             = each.value.destination
  schedule = {
    mode      = "ALWAYS"
    normalize = true
  }

  lifecycle {
    prevent_destroy = true
  }
}
