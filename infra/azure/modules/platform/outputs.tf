output "resource_group_name" {
  value = azurerm_resource_group.this.name
}

output "container_app_environment_id" {
  value = azurerm_container_app_environment.this.id
}

output "container_registry_login_server" {
  value = azurerm_container_registry.this.login_server
}

output "workload_identity_id" {
  value = azurerm_user_assigned_identity.workload.id
}

output "runtime_storage_name" {
  value = azurerm_container_app_environment_storage.runtime.name
}

output "storage_account_name" {
  value = azurerm_storage_account.runtime.name
}
