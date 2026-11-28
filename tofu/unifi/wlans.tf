variable "wlan_id" {
  type = string
}

variable "wlan_baseline" {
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

resource "unifi_wlan" "existing" {
  lifecycle {
    prevent_destroy = true
  }

  site                       = "default"
  name                       = var.wlan_baseline.name
  network_id                 = var.wlan_baseline.network_id
  user_group_id              = var.wlan_baseline.user_group_id
  security                   = var.wlan_baseline.security
  wpa_mode                   = var.wlan_baseline.wpa_mode
  wpa_enc                    = var.wlan_baseline.wpa_enc
  enabled                    = var.wlan_baseline.enabled
  hide_ssid                  = var.wlan_baseline.hide_ssid
  is_guest                   = var.wlan_baseline.is_guest
  multicast_enhance          = var.wlan_baseline.multicast_enhance
  l2_isolation               = var.wlan_baseline.l2_isolation
  dtim_mode                  = var.wlan_baseline.dtim_mode
  dtim_na                    = var.wlan_baseline.dtim_na
  dtim_ng                    = var.wlan_baseline.dtim_ng
  minrate_setting_preference = var.wlan_baseline.minrate_setting_preference
  bss_transition             = var.wlan_baseline.bss_transition
  fast_roaming_enabled       = var.wlan_baseline.fast_roaming_enabled
  pmf_mode                   = var.wlan_baseline.pmf_mode
  ap_group_ids               = var.wlan_baseline.ap_group_ids
  ap_group_mode              = var.wlan_baseline.ap_group_mode
  wlan_bands                 = var.wlan_baseline.wlan_bands
  wlan_band                  = var.wlan_baseline.wlan_band
  wpa3_support               = var.wlan_baseline.wpa3_support
  wpa3_transition            = var.wlan_baseline.wpa3_transition
}
