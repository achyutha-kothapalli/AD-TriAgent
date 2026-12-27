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

module "platform" {
  source = "../../modules/platform"

  name_prefix  = module.workload.name_prefix
  location     = var.location
  key_vault_id = var.key_vault_id
  tags         = module.workload.common_tags
}

module "services" {
  source = "../../modules/services"

  name_prefix                     = module.workload.name_prefix
  location                        = var.location
  resource_group_name             = module.platform.resource_group_name
  container_app_environment_id    = module.platform.container_app_environment_id
  container_registry_login_server = module.platform.container_registry_login_server
  workload_identity_id            = module.platform.workload_identity_id
  backend_secrets_identity_id     = module.platform.backend_secrets_identity_id
  backend_secret_uris             = var.backend_secret_uris
  runtime_storage_name            = module.platform.runtime_storage_name
  backend_image                   = var.backend_image
  frontend_image                  = var.frontend_image
  backend_environment             = module.workload.backend_environment
  backend_replicas                = var.backend_replicas
  frontend_replicas               = var.frontend_replicas
  tags                            = module.workload.common_tags

  depends_on = [module.platform]
}
