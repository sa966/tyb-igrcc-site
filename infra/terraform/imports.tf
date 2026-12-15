# Adopt the resources that already exist (Terraform >= 1.5), so the first apply
# takes them over instead of creating duplicates. Safe to delete after that apply.

import {
  to = cloudflare_record.app["admin"]
  id = "${var.cloudflare_zone_id}/a4edc3f787ced0ba21ca0077e1afdeb0"
}

import {
  to = cloudflare_record.app["api"]
  id = "${var.cloudflare_zone_id}/6eb8bff081b461ed0fc427ff27cd5561"
}

import {
  to = cloudflare_record.app["repository"]
  id = "${var.cloudflare_zone_id}/8d79b0d4e1bc97ffc23646c132421d22"
}

import {
  to = cloudflare_record.app["scoreboard"]
  id = "${var.cloudflare_zone_id}/da9d95ca83b1becd1f682e36fad68923"
}

import {
  to = cloudflare_record.app["starter"]
  id = "${var.cloudflare_zone_id}/b22e6341310a4034348dfe327d58f823"
}

import {
  to = cloudflare_record.mail["cname_bounce_zem"]
  id = "${var.cloudflare_zone_id}/7bc83eb435f67dcab103607cb3e40fdb"
}

import {
  to = cloudflare_record.mail["mx_root_50"]
  id = "${var.cloudflare_zone_id}/248e84628e1fd27caf07c732166718ac"
}

import {
  to = cloudflare_record.mail["mx_root_20"]
  id = "${var.cloudflare_zone_id}/7aa494955ad00f7445dd4d208beed5e8"
}

import {
  to = cloudflare_record.mail["mx_root_10"]
  id = "${var.cloudflare_zone_id}/4e2721c2cd676af3cf62802a6ad28687"
}

import {
  to = cloudflare_record.mail["txt_2265449__domainkey"]
  id = "${var.cloudflare_zone_id}/425350b53f4c0c620031619cd0d51635"
}

import {
  to = cloudflare_record.mail["txt_root_spf"]
  id = "${var.cloudflare_zone_id}/b70c1236a6bde3b11bc0f174e35899a6"
}

import {
  to = cloudflare_record.mail["txt_root_zoho_verify"]
  id = "${var.cloudflare_zone_id}/6461e9be225f211b5b8e5d81b4ca52c0"
}

import {
  to = cloudflare_record.mail["txt_zmail__domainkey"]
  id = "${var.cloudflare_zone_id}/35117013cb0551a05005666a1f70c4e0"
}

import {
  to = digitalocean_droplet.prod
  id = var.prod_droplet_import_id
}
