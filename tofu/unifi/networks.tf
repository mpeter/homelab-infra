variable "network_id" {
  type = string
}

variable "baseline" {
  type = object({
    name                = string
    subnet              = string
    purpose             = string
    enabled             = bool
    setting_preference  = string
    domain_name         = string
    firewall_zone_id    = string
    multicast_dns       = bool
    internet_access     = bool
    ipv6_interface_type = string
    dhcp_enabled        = bool
    guard_enabled       = bool
    dhcp_start          = string
    dhcp_stop           = string
    dhcp_lease          = string
    dhcp_conflict       = bool
    guard_servers       = list(string)
  })
}

resource "unifi_network" "default" {
  lifecycle {
    prevent_destroy = true
  }

  site                = "default"
  name                = var.baseline.name
  subnet              = var.baseline.subnet
  purpose             = var.baseline.purpose
  enabled             = var.baseline.enabled
  setting_preference  = var.baseline.setting_preference
  domain_name         = var.baseline.domain_name
  firewall_zone_id    = var.baseline.firewall_zone_id
  multicast_dns       = var.baseline.multicast_dns
  internet_access     = var.baseline.internet_access
  ipv6_interface_type = var.baseline.ipv6_interface_type
  dhcp_server = {
    enabled           = var.baseline.dhcp_enabled
    start             = var.baseline.dhcp_start
    stop              = var.baseline.dhcp_stop
    leasetime         = var.baseline.dhcp_lease
    conflict_checking = var.baseline.dhcp_conflict
  }
  dhcp_guarding = {
    enabled = var.baseline.guard_enabled
    servers = var.baseline.guard_servers
  }
}
