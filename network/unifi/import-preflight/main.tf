terraform {
  required_version = "= 1.13.0"

  required_providers {
    unifi = {
      source  = "registry.opentofu.org/ubiquiti-community/unifi"
      version = "= 0.59.0"
    }
  }

  backend "local" {}

  encryption {
    key_provider "pbkdf2" "state" {
      passphrase               = var.state_passphrase
      encrypted_metadata_alias = "r720-unifi-preflight-state"
    }

    method "aes_gcm" "state" {
      keys = key_provider.pbkdf2.state
    }

    state {
      method   = method.aes_gcm.state
      enforced = true
    }

    plan {
      method   = method.aes_gcm.state
      enforced = true
    }
  }
}

variable "state_passphrase" {
  type      = string
  sensitive = true

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

provider "unifi" {
  site            = "default"
  allow_insecure  = false
  cloud_connector = false
}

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
    dhcp_start          = string
    dhcp_stop           = string
    dhcp_lease          = string
    dhcp_conflict       = bool
    guard_servers       = list(string)
  })
}

import {
  to = unifi_network.default
  id = var.network_id
}

resource "unifi_network" "default" {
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
    enabled           = true
    start             = var.baseline.dhcp_start
    stop              = var.baseline.dhcp_stop
    leasetime         = var.baseline.dhcp_lease
    conflict_checking = var.baseline.dhcp_conflict
  }
  dhcp_guarding = {
    enabled = true
    servers = var.baseline.guard_servers
  }
}
