resource "azurerm_container_app" "backend" {
  name                         = "${var.name_prefix}-backend"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"
  tags                         = var.tags

  lifecycle {
    precondition {
      condition     = length(var.backend_secret_uris) == 0 || var.backend_secrets_identity_id != null
      error_message = "Secret references require an assigned backend Key Vault identity."
    }
    precondition {
      condition     = var.backend_environment.CHECKPOINT_BACKEND != "postgresql" || contains(keys(var.backend_secret_uris), "CHECKPOINT_DATABASE_URL")
      error_message = "PostgreSQL checkpoints require a CHECKPOINT_DATABASE_URL secret reference."
    }
    precondition {
      condition     = var.backend_environment.LLM_ENABLED != "true" || contains(keys(var.backend_secret_uris), "LLM_API_KEY")
      error_message = "Enabled LLM requires an LLM_API_KEY secret reference."
    }
  }

  identity {
    type         = "UserAssigned"
    identity_ids = compact([var.workload_identity_id, var.backend_secrets_identity_id])
  }

  dynamic "secret" {
    for_each = var.backend_secret_uris
    content {
      name                = lower(replace(secret.key, "_", "-"))
      key_vault_secret_id = secret.value
      identity            = var.backend_secrets_identity_id
    }
  }

  registry {
    server   = var.container_registry_login_server
    identity = var.workload_identity_id
  }

  template {
    min_replicas = var.backend_replicas
    max_replicas = var.backend_replicas

    container {
      name   = "backend"
      image  = var.backend_image
      cpu    = 0.5
      memory = "1Gi"

      dynamic "env" {
        for_each = var.backend_environment
        content {
          name  = env.key
          value = env.value
        }
      }

      dynamic "env" {
        for_each = var.backend_secret_uris
        content {
          name        = env.key
          secret_name = lower(replace(env.key, "_", "-"))
        }
      }

      volume_mounts {
        name = "application-data"
        path = "/app/data"
      }

      liveness_probe {
        transport = "HTTP"
        port      = 8000
        path      = "/health"
      }

      readiness_probe {
        transport = "HTTP"
        port      = 8000
        path      = "/ready"
      }
    }

    volume {
      name         = "application-data"
      storage_type = "AzureFile"
      storage_name = var.runtime_storage_name
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8000
    transport        = "http"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

}

resource "azurerm_container_app" "frontend" {
  name                         = "${var.name_prefix}-frontend"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = var.resource_group_name
  revision_mode                = "Single"
  tags                         = var.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [var.workload_identity_id]
  }

  registry {
    server   = var.container_registry_login_server
    identity = var.workload_identity_id
  }

  template {
    min_replicas = var.frontend_replicas
    max_replicas = var.frontend_replicas

    container {
      name   = "frontend"
      image  = var.frontend_image
      cpu    = 0.25
      memory = "0.5Gi"
    }
  }

  ingress {
    external_enabled = true
    target_port      = 80
    transport        = "http"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

}

resource "azurerm_container_app_job" "seed_corpus" {
  name                         = "${var.name_prefix}-seed-corpus"
  location                     = var.location
  resource_group_name          = var.resource_group_name
  container_app_environment_id = var.container_app_environment_id
  replica_timeout_in_seconds   = 1800
  replica_retry_limit          = 0
  tags                         = var.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [var.workload_identity_id]
  }

  registry {
    server   = var.container_registry_login_server
    identity = var.workload_identity_id
  }

  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }

  template {
    container {
      name    = "seed-corpus"
      image   = var.backend_image
      cpu     = 0.5
      memory  = "1Gi"
      command = ["triagent-entrypoint"]
      args    = ["/app/backend/.venv/bin/python", "-m", "app.scenarios.generate", "--count", "30", "--output", "/app/data/generated"]

      env {
        name  = "TRIAGE_MANAGE_RUNTIME_OWNERSHIP"
        value = "false"
      }

      volume_mounts {
        name = "application-data"
        path = "/app/data"
      }
    }

    volume {
      name         = "application-data"
      storage_type = "AzureFile"
      storage_name = var.runtime_storage_name
    }
  }

}
