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

variable "wlan_id" {
  type = string
}

variable "baseline" {
  type = object({
    name                       = string
    network_id                 = string
    user_group_id              = string
    security                   = string
    wpa_mode                   = string
    wpa_enc                    = string
    enabled                    = bool
    hide_ssid                  = bool
    is_guest                   = bool
    multicast_enhance          = bool
    l2_isolation               = bool
    dtim_mode                  = string
    dtim_na                    = number
    dtim_ng                    = number
    minrate_setting_preference = string
    bss_transition             = bool
    fast_roaming_enabled       = bool
    pmf_mode                   = string
    ap_group_ids               = set(string)
    ap_group_mode              = string
    wlan_bands                 = set(string)
    wlan_band                  = string
    wpa3_support               = bool
    wpa3_transition            = bool
  })
}

import {
  to = unifi_wlan.existing
  id = var.wlan_id
}

resource "unifi_wlan" "existing" {
  site                       = "default"
  name                       = var.baseline.name
  network_id                 = var.baseline.network_id
  user_group_id              = var.baseline.user_group_id
  security                   = var.baseline.security
  wpa_mode                   = var.baseline.wpa_mode
  wpa_enc                    = var.baseline.wpa_enc
  enabled                    = var.baseline.enabled
  hide_ssid                  = var.baseline.hide_ssid
  is_guest                   = var.baseline.is_guest
  multicast_enhance          = var.baseline.multicast_enhance
  l2_isolation               = var.baseline.l2_isolation
  dtim_mode                  = var.baseline.dtim_mode
  dtim_na                    = var.baseline.dtim_na
  dtim_ng                    = var.baseline.dtim_ng
  minrate_setting_preference = var.baseline.minrate_setting_preference
  bss_transition             = var.baseline.bss_transition
  fast_roaming_enabled       = var.baseline.fast_roaming_enabled
  pmf_mode                   = var.baseline.pmf_mode
  ap_group_ids               = var.baseline.ap_group_ids
  ap_group_mode              = var.baseline.ap_group_mode
  wlan_bands                 = var.baseline.wlan_bands
  wlan_band                  = var.baseline.wlan_band
  wpa3_support               = var.baseline.wpa3_support
  wpa3_transition            = var.baseline.wpa3_transition
}
