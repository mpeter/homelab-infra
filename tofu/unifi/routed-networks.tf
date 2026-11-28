variable "enable_lab_segmentation" {
  description = "Enable the ADR 0015 network candidate only after the complete segmentation change passes its reviewed admission gates."
  type        = bool
  default     = false
}

variable "enable_lab_management_boundary" {
  description = "Create the management network as the first stage of the accepted segmentation design."
  type        = bool
  default     = false

  validation {
    condition = !var.enable_lab_management_boundary || (
      var.enable_lab_firewall_zones &&
      var.enable_lab_firewall_policies &&
      !var.enable_lab_segmentation
    )
    error_message = "Management staging requires existing lab zones and policies, with full segmentation disabled."
  }
}

locals {
  lab_routed_networks = {
    management  = { name = "lab-management", vlan = 10 }
    development = { name = "lab-development", vlan = 20 }
    openshift   = { name = "lab-openshift", vlan = 30 }
    services    = { name = "lab-services", vlan = 40 }
  }
}

resource "unifi_network" "lab_routed" {
  for_each = var.enable_lab_segmentation ? local.lab_routed_networks : (
    var.enable_lab_management_boundary ? {
      management = local.lab_routed_networks.management
    } : {}
  )

  site                = "default"
  name                = each.value.name
  vlan                = each.value.vlan
  purpose             = "corporate"
  third_party_gateway = false
  gateway_type        = "default"
  subnet              = "10.72.${each.value.vlan}.1/24"
  enabled             = true
  setting_preference  = "manual"
  firewall_zone_id    = unifi_firewall_zone.lab[each.key].id
  auto_scale          = false
  ipv6_interface_type = "none"
  ipv6_ra             = false
  multicast_dns       = false

  dhcp_server = {
    enabled = true
    start   = "10.72.${each.value.vlan}.100"
    stop    = "10.72.${each.value.vlan}.199"
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "unifi_network" "lab_storage" {
  count = var.enable_lab_segmentation ? 1 : 0

  site                = "default"
  name                = "lab-storage"
  vlan                = 50
  purpose             = "vlan-only"
  third_party_gateway = true
  enabled             = true
  internet_access     = false

  dhcp_server = {
    enabled = false
  }

  lifecycle {
    prevent_destroy = true
  }
}
