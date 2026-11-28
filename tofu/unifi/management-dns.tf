variable "management_dns_records" {
  description = "Explicit management A records; empty until the reviewed DNS change is admitted."
  type        = map(string)
  default     = {}

  validation {
    condition = length(var.management_dns_records) == 0 || toset(keys(var.management_dns_records)) == toset([
      "pve01.lab.kcd.one",
      "idrac01.lab.kcd.one",
      "nas01.lab.kcd.one",
    ])
    error_message = "Supply either no records or exactly the three approved management names."
  }

  validation {
    condition = alltrue([
      for address in values(var.management_dns_records) :
      can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+$", address)) && can(cidrhost("${address}/32", 0))
    ])
    error_message = "Management A records require valid IPv4 addresses from current verified inventory."
  }
}

resource "unifi_dns_record" "management" {
  for_each = var.management_dns_records

  site        = "default"
  name        = each.key
  record_type = "A"
  value       = each.value
  enabled     = true
  ttl         = "300s"
}
