terraform {
  required_version = ">= 1.5"
  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 4.52"
    }
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.46"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }

  # Local state by default (gitignored). To share state, use a DigitalOcean
  # Spaces bucket (S3-compatible) and re-run `terraform init -migrate-state`:
  # backend "s3" {
  #   bucket                      = "tyb-terraform"
  #   key                         = "tyb/terraform.tfstate"
  #   region                      = "us-east-1"
  #   endpoints                   = { s3 = "https://nyc3.digitaloceanspaces.com" }
  #   skip_credentials_validation = true
  #   skip_region_validation      = true
  #   skip_requesting_account_id  = true
  #   skip_s3_checksum            = true
  #   use_path_style              = true
  # }
}

# Tokens come from the environment (see README): CLOUDFLARE_API_TOKEN and
# DIGITALOCEAN_TOKEN.
provider "cloudflare" {}
provider "digitalocean" {}
