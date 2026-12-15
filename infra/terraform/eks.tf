# Using the community terraform-aws-modules/eks module rather than
# hand-rolling IAM roles, OIDC provider wiring, and node group launch
# templates: that module is the de-facto standard for EKS in production
# Terraform and re-implementing it by hand would be a security liability,
# not a demonstration of skill.

module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.0"

  cluster_name    = "${var.project_name}-${var.environment}"
  cluster_version = "1.31"

  vpc_id     = aws_vpc.main.id
  subnet_ids = aws_subnet.private[*].id

  eks_managed_node_groups = {
    default = {
      instance_types = ["t3.large"]
      min_size       = 2
      max_size       = 8
      desired_size   = 3
    }
  }

  cluster_endpoint_public_access = true

  tags = { Environment = var.environment }
}
