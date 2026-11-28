variable "enable_vpn_idrac_https" {
  description = "Allow only Matts-iPhone VPN peer 192.168.4.10 to iDRAC HTTPS, with established/related responses."
  type        = bool
  default     = false

  validation {
    condition = !var.enable_vpn_idrac_https || (
      var.enable_lab_management_boundary && var.enable_lab_firewall_zones &&
      var.enable_lab_firewall_policies && !var.enable_lab_segmentation
    )
    error_message = "VPN iDRAC HTTPS requires the existing management boundary, zones and policies with full segmentation disabled."
  }
}

locals {
  vpn_idrac_peer = merge(local.lab_policy_endpoint, {
    zone_id = "6882db3358c4e952bbf32ae8", matching_target = "IP", ips = ["192.168.4.10/32"]
  })
  vpn_idrac_service = merge(local.lab_policy_endpoint, {
    zone_id = local.lab_policy_zone_ids.management, matching_target = "IP", ips = ["10.72.10.11/32"],
    port    = "443", port_matching_type = "SPECIFIC"
  })
  vpn_idrac_policies = {
    https = {
      source                = local.vpn_idrac_peer, destination = local.vpn_idrac_service,
      connection_state_type = "ALL", connection_states = []
    }
    https-return = {
      source                = local.vpn_idrac_service, destination = local.vpn_idrac_peer,
      connection_state_type = "CUSTOM", connection_states = ["ESTABLISHED", "RELATED"]
    }
  }
}

resource "unifi_firewall_policy" "vpn_idrac" {
  for_each = var.enable_vpn_idrac_https ? local.vpn_idrac_policies : {}

  site                    = "default"
  name                    = "lab-vpn-idrac-${each.key}"
  action                  = "ALLOW"
  enabled                 = true
  protocol                = "tcp"
  ip_version              = "IPV4"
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
