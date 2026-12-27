variables {
  project_name   = "triagent"
  environment    = "dev"
  backend_image  = "backend:example"
  frontend_image = "frontend:example"
}

run "default_model_is_disabled" {
  command = plan
  assert {
    condition     = output.backend_environment.LLM_ENABLED == "false"
    error_message = "The default cloud workload must not enable an LLM."
  }
}

run "azure_model_configuration_is_forwarded" {
  command = plan
  variables {
    llm_config = {
      enabled           = true
      provider          = "azure_openai"
      model             = "example-model"
      base_url          = ""
      azure_endpoint    = "https://example.openai.azure.com/"
      azure_deployment  = "example-deployment"
      azure_api_version = "2024-10-21"
    }
  }
  assert {
    condition     = output.backend_environment.AZURE_OPENAI_DEPLOYMENT == "example-deployment" && output.backend_environment.LLM_ENABLED == "true"
    error_message = "Azure model settings must be forwarded to the server environment."
  }
}

run "invalid_azure_model_is_rejected" {
  command = plan
  variables {
    llm_config = {
      enabled           = true
      provider          = "azure_openai"
      model             = "example-model"
      base_url          = ""
      azure_endpoint    = ""
      azure_deployment  = "example-deployment"
      azure_api_version = "2024-10-21"
    }
  }
  expect_failures = [var.llm_config]
}
