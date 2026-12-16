output "backend_url" {
  value = module.services.backend_url
}

output "frontend_url" {
  value = module.services.frontend_url
}

output "seed_corpus_job_name" {
  value = module.services.seed_corpus_job_name
}

output "container_registry_login_server" {
  value = module.platform.container_registry_login_server
}

output "runtime_storage_account" {
  value = module.platform.storage_account_name
}

output "resource_group_name" {
  value = module.platform.resource_group_name
}
