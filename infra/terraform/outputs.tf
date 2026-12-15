output "prod_ip" {
  value = local.prod_ip
}

output "hostnames" {
  value = [for h in var.prod_hostnames : "${h}.${var.zone_name}"]
}

output "origin_cert_files" {
  value = [local_sensitive_file.origin_cert.filename, local_sensitive_file.origin_key.filename]
}
