# DNS for tybigrcc.ng. App hostnames point at the prod droplet (or staging_ip);
# mail records (ZeptoMail sending, Zoho mailbox) are copied from the live zone.

locals {
  mail_records = {
    cname_bounce_zem = {
      name    = "bounce-zem"
      type    = "CNAME"
      content = "cluster89.zeptomail.com"
      ttl     = 600
    }
    mx_root_50 = {
      name     = "@"
      type     = "MX"
      content  = "mx3.zoho.com"
      ttl      = 1
      priority = 50
    }
    mx_root_20 = {
      name     = "@"
      type     = "MX"
      content  = "mx2.zoho.com"
      ttl      = 1
      priority = 20
    }
    mx_root_10 = {
      name     = "@"
      type     = "MX"
      content  = "mx.zoho.com"
      ttl      = 1
      priority = 10
    }
    txt_2265449__domainkey = {
      name    = "2265449._domainkey"
      type    = "TXT"
      content = "\"k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAk9kOVJaibG+kJyF+fLfVRCMQiHBTa3ibOzVhnMmNsul9ceMu7g0uhmy5HSFWNOSb4HU4qRhXE7O1YjbVoPYXXarCqW5lw4zBpAc2QnLqPA2tGmPD+LZojVy453suuMbJwKwaJMB4OmEIdXdMU3tpfZ6SWQAgff2TXaDI6+vgWrcvmxeDmYGhELphb6uSKd/3PoLcgfv+I1\" \"b5DIBJCuFwHjdGwt4Cr+ib/HeAVH0U/ibE8kyA5dTZOpUPjeQNhcquYQvq5qQECQPJ2Xc4UdmxdInvytbwvwuGs9k1gTJ6SP8HRIETBbM6IG+N5/jwNSeNm28+/UHxUUCE4XiTmJ6cRwIDAQAB\""
      ttl     = 600
    }
    txt_root_spf = {
      name    = "@"
      type    = "TXT"
      content = "\"v=spf1 include:zohomail.com ~all\""
      ttl     = 1
    }
    txt_root_zoho_verify = {
      name    = "@"
      type    = "TXT"
      content = "\"zoho-verification=zb61691599.zmverify.zoho.com\""
      ttl     = 1
    }
    txt_zmail__domainkey = {
      name    = "zmail._domainkey"
      type    = "TXT"
      content = "\"v=DKIM1; k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCJCZitnWcv3iaWyMjtqhaDnZTyDOYxdRDC9U+J/QeKn4/r9nk3JruL37z66vedpiPFCH+sRClZ3K/XaHn69UPAB+mZguzk06jbkmX5Jc1T43eX9w0D4QjILzO/NpLz44BnWoQNMvJMZd7cVDPWVAICwm4Rx90kZOJBOXBO7z96SwIDAQAB\""
      ttl     = 1
    }
  }
}

resource "cloudflare_record" "app" {
  for_each = toset(var.prod_hostnames)
  zone_id  = var.cloudflare_zone_id
  name     = each.value
  type     = "A"
  content  = local.prod_ip
  proxied  = true
  ttl      = 1
  comment  = "TYB prod"
}

# tybigrcc.ng and www.tybigrcc.ng: nginx on prod redirects both to the admin.
resource "cloudflare_record" "root" {
  for_each = toset([var.zone_name, "www"])
  zone_id  = var.cloudflare_zone_id
  name     = each.value
  type     = "A"
  content  = local.prod_ip
  proxied  = true
  ttl      = 1
  comment  = "TYB prod (redirects to admin)"
}

# Website and CMS (apps/site) on prod.
resource "cloudflare_record" "cms" {
  zone_id = var.cloudflare_zone_id
  name    = var.cms_hostname
  type    = "A"
  content = local.prod_ip
  proxied = true
  ttl     = 1
  comment = "TYB website and CMS (prod)"
}

# Staging (shared server): stg (website), stg-cms (CMS) and stg-admin (admin) point at the staging
# IP and are managed in Cloudflare by hand, not here.

resource "cloudflare_record" "mail" {
  for_each = local.mail_records
  zone_id  = var.cloudflare_zone_id
  name     = each.value.name
  type     = each.value.type
  content  = each.value.content
  ttl      = each.value.ttl
  priority = lookup(each.value, "priority", null)
  proxied  = false
}
