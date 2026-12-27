data "aws_availability_zones" "available" {
  state = "available"
}

module "workload" {
  source = "../../../modules/workload-contract"

  project_name       = var.project_name
  environment        = var.environment
  backend_image      = var.backend_image
  frontend_image     = var.frontend_image
  backend_replicas   = var.backend_replicas
  frontend_replicas  = var.frontend_replicas
  graph_backend      = var.graph_backend
  checkpoint_backend = var.checkpoint_backend
  llm_config         = var.llm_config
  rag_backend        = var.rag_backend
  qdrant_url         = var.qdrant_url
  auth_mode          = var.auth_mode
  auth_issuer        = var.auth_issuer
  auth_audience      = var.auth_audience
  auth_jwks_url      = var.auth_jwks_url
  auth_roles_claim   = var.auth_roles_claim
  auth_name_claim    = var.auth_name_claim
  cors_origins       = var.cors_origins
  tags               = var.tags
}

module "network" {
  source = "../../modules/network"

  name_prefix           = module.workload.name_prefix
  vpc_cidr              = var.vpc_cidr
  availability_zones    = slice(data.aws_availability_zones.available.names, 0, 2)
  allowed_ingress_cidrs = var.allowed_ingress_cidrs
  tags                  = module.workload.common_tags
}

module "runtime" {
  source = "../../modules/runtime"

  name_prefix               = module.workload.name_prefix
  subnet_ids                = module.network.public_subnet_ids
  runtime_security_group_id = module.network.runtime_security_group_id
  tags                      = module.workload.common_tags
}

module "services" {
  source = "../../modules/services"

  name_prefix                     = module.workload.name_prefix
  aws_region                      = var.aws_region
  vpc_id                          = module.network.vpc_id
  subnet_ids                      = module.network.public_subnet_ids
  load_balancer_security_group_id = module.network.load_balancer_security_group_id
  backend_security_group_id       = module.network.backend_security_group_id
  frontend_security_group_id      = module.network.frontend_security_group_id
  runtime_file_system_id          = module.runtime.file_system_id
  runtime_access_point_id         = module.runtime.access_point_id
  backend_image                   = var.backend_image
  frontend_image                  = var.frontend_image
  backend_environment             = module.workload.backend_environment
  backend_secret_arns             = var.backend_secret_arns
  backend_replicas                = var.backend_replicas
  frontend_replicas               = var.frontend_replicas
  tags                            = module.workload.common_tags
}
