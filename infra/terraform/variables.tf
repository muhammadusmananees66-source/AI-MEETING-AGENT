variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "project_name" {
  type    = string
  default = "meeting-platform"
}

variable "environment" {
  type    = string
  default = "production"
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.medium"
}

variable "db_username" {
  type      = string
  default   = "meeting_platform_app"
  sensitive = true
}

variable "db_password" {
  type      = string
  sensitive = true
  # No default: must be supplied via TF_VAR_db_password or a secrets-backed
  # tfvars file. Never hardcode this.
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.small"
}
