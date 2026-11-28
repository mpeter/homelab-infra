terraform {
  required_providers {
    unifi = {
      source  = "registry.opentofu.org/ubiquiti-community/unifi"
      version = "= 0.59.0"
    }
  }
}

provider "unifi" {
  site            = "default"
  allow_insecure  = false
  cloud_connector = false
}

data "unifi_network" "default" {
  site = "default"
  name = "Default"
  timeouts = {
    read = "30s"
  }
}

data "unifi_firewall_zone" "internal" {
  site = "default"
  name = "Internal"
  timeouts = {
    read = "30s"
  }
}

data "unifi_firewall_zone" "external" {
  site = "default"
  name = "External"
  timeouts = {
    read = "30s"
  }
}
