resource "unifi_client" "usb" {
  lifecycle {
    prevent_destroy = true
  }

  site     = "default"
  mac      = "3c:18:a0:44:1e:95"
  fixed_ip = "192.168.0.190"
}
