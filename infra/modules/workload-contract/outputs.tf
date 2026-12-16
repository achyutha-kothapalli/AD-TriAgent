output "name_prefix" {
  description = "Consistent provider-safe prefix for resource names."
  value       = local.name_prefix
}

output "common_tags" {
  description = "Common resource tags to apply in the selected cloud."
  value       = local.common_tags
}

output "backend_environment" {
  description = "Non-secret FastAPI configuration supplied to the backend container."
  value       = local.backend_environment
}

output "runtime_mount_path" {
  description = "Container path that must persist generated scenarios and runtime state."
  value       = "/app/data"
}
