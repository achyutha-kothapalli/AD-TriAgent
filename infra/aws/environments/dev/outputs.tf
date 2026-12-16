output "application_url" {
  value = module.services.application_url
}

output "corpus_bucket_name" {
  description = "Private, versioned corpus archive. Copy generated scenarios to the EFS runtime before serving the demo."
  value       = module.runtime.corpus_bucket_name
}

output "backend_repository_url" {
  value = module.services.backend_repository_url
}

output "frontend_repository_url" {
  value = module.services.frontend_repository_url
}

output "backend_task_definition_arn" {
  value = module.services.backend_task_definition_arn
}

output "ecs_cluster_arn" {
  value = module.services.cluster_arn
}

output "public_subnet_ids" {
  value = module.network.public_subnet_ids
}

output "backend_security_group_id" {
  value = module.network.backend_security_group_id
}
