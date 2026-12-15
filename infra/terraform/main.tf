# ---- DigitalOcean: prod droplet + firewall ---------------------------------

resource "digitalocean_droplet" "prod" {
  name       = var.prod_droplet.name
  region     = var.prod_droplet.region
  size       = var.prod_droplet.size
  image      = var.prod_droplet.image
  ssh_keys   = var.ssh_key_fingerprints
  monitoring = true

  lifecycle {
    # An adopted droplet must never be rebuilt because these differ from creation time.
    ignore_changes = [image, ssh_keys, user_data]
  }
}

locals {
  prod_ip   = digitalocean_droplet.prod.ipv4_address
  web_cidrs = var.restrict_web_to_cloudflare ? concat(data.cloudflare_ip_ranges.cf.ipv4_cidr_blocks, data.cloudflare_ip_ranges.cf.ipv6_cidr_blocks) : ["0.0.0.0/0", "::/0"]
}

data "cloudflare_ip_ranges" "cf" {}

resource "digitalocean_firewall" "prod" {
  name        = "tyb-prod"
  droplet_ids = [digitalocean_droplet.prod.id]

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = var.admin_ssh_cidrs
  }
  inbound_rule {
    protocol         = "tcp"
    port_range       = "80"
    source_addresses = local.web_cidrs
  }
  inbound_rule {
    protocol         = "tcp"
    port_range       = "443"
    source_addresses = local.web_cidrs
  }
  inbound_rule {
    protocol         = "icmp"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }
  outbound_rule {
    protocol              = "udp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }
  outbound_rule {
    protocol              = "icmp"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }
}

# ---- Cloudflare: zone settings + origin certificate ------------------------

resource "cloudflare_zone_settings_override" "tyb" {
  zone_id = var.cloudflare_zone_id
  settings {
    ssl              = var.ssl_mode
    always_use_https = "on"
    min_tls_version  = "1.2"
    websockets       = "on"
  }
}

# Origin certificate for nginx (lets SSL mode go to "strict").
resource "tls_private_key" "origin" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_cert_request" "origin" {
  private_key_pem = tls_private_key.origin.private_key_pem
  subject {
    common_name = var.zone_name
  }
}

resource "cloudflare_origin_ca_certificate" "origin" {
  csr                = tls_cert_request.origin.cert_request_pem
  hostnames          = [var.zone_name, "*.${var.zone_name}"]
  request_type       = "origin-rsa"
  requested_validity = 5475
}

resource "local_sensitive_file" "origin_cert" {
  filename        = pathexpand("${var.origin_cert_dir}/origin.pem")
  content         = cloudflare_origin_ca_certificate.origin.certificate
  file_permission = "0600"
}

resource "local_sensitive_file" "origin_key" {
  filename        = pathexpand("${var.origin_cert_dir}/origin.key")
  content         = tls_private_key.origin.private_key_pem
  file_permission = "0600"
}
