variable "enable_lab_firewall_zones" {
  description = "Create empty lab zones as the first firewall stage; networks remain detached until policy ordering and packet acceptance are verified."
  type        = bool
  default     = false
}

resource "unifi_firewall_zone" "lab" {
  for_each = var.enable_lab_firewall_zones ? local.lab_routed_networks : {}

  site = "default"
  name = each.value.name

  lifecycle {
    prevent_destroy = true
  }
}
