terraform {
  required_version = ">= 1.7"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Remote state — replace with your org's bucket/table before first apply.
  backend "s3" {
    bucket         = "REPLACE_ME-meeting-platform-tfstate"
    key            = "meeting-platform/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "REPLACE_ME-terraform-locks"
    encrypt        = true
  }
}

provider "aws" {
  region = var.aws_region
}
