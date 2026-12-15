variable "cloudflare_zone_id" {
  description = "Zone id of tybigrcc.ng"
  type        = string
  default     = "f131badabcf58d64a01425c1ed910d2c"
}

variable "zone_name" {
  type    = string
  default = "tybigrcc.ng"
}

variable "prod_hostnames" {
  description = "Subdomains served by the prod droplet"
  type        = list(string)
  default     = ["api", "admin", "repository", "starter", "scoreboard"]
}

variable "cms_hostname" {
  description = "Subdomain of the website and CMS on the prod droplet"
  type        = string
  default     = "cms"
}

variable "staging_ip" {
  description = "Staging server (shared with other projects, not managed by Terraform)"
  type        = string
  default     = "159.65.100.108"
}

variable "ssl_mode" {
  description = "Cloudflare SSL mode: switch to \"strict\" once the origin certificate is installed on every server"
  type        = string
  default     = "full"
}

variable "prod_droplet" {
  description = "Prod droplet shape (matches the current server)"
  type = object({
    name   = string
    region = string
    size   = string
    image  = string
  })
  default = {
    name   = "ubuntu-s-1vcpu-1gb-nyc1"
    region = "nyc1"
    size   = "s-1vcpu-1gb"
    image  = "ubuntu-24-04-x64"
  }
}

variable "prod_droplet_import_id" {
  description = "Id of the existing prod droplet to adopt (see imports.tf)"
  type        = string
  default     = "604265445"
}

variable "ssh_key_fingerprints" {
  description = "DigitalOcean SSH key fingerprints added to a newly created droplet"
  type        = list(string)
  default     = []
}

variable "admin_ssh_cidrs" {
  description = "Addresses allowed to SSH to prod"
  type        = list(string)
  default     = ["0.0.0.0/0", "::/0"]
}

variable "restrict_web_to_cloudflare" {
  description = "Allow 80/443 only from Cloudflare. Keep false while the legacy domain (not proxied) still points at prod."
  type        = bool
  default     = false
}

variable "origin_cert_dir" {
  description = "Where the Cloudflare origin certificate and key are written for Ansible (outside the repo)"
  type        = string
  default     = "~/.config/tyb/origin"
}
