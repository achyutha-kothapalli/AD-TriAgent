import pytest
from langchain_openai import AzureChatOpenAI, ChatOpenAI

from app.config import Settings
from app.llm import create_chat_model, llm_client_options


def test_llm_client_options_use_a_configured_openai_compatible_base_url() -> None:
    settings = Settings(
        llm_provider="openai_compatible",
        llm_api_key="test-key",
        llm_model="test-model",
        llm_base_url="https://llm.example.test/v1",
    )

    assert llm_client_options(settings) == {
        "api_key": "test-key",
        "base_url": "https://llm.example.test/v1",
    }


def test_llm_client_options_are_none_without_a_key() -> None:
    assert llm_client_options(Settings(llm_api_key=None)) is None


def test_legacy_base_url_configuration_infers_openai_compatible_provider() -> None:
    settings = Settings(
        llm_api_key="test-key",
        llm_model="test-model",
        llm_base_url="https://llm.example.test/v1",
    )

    assert settings.llm_provider == "openai_compatible"


def test_chat_model_uses_the_langchain_openai_adapter() -> None:
    model = create_chat_model(
        Settings(
            llm_provider="openai_compatible",
            llm_api_key="test-key",
            llm_model="test-model",
            llm_base_url="https://llm.example.test/v1",
        )
    )

    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "test-model"
    assert model.temperature == 0.2
    assert model.max_retries == 0
    assert str(model.openai_api_base) == "https://llm.example.test/v1"


def test_azure_openai_client_uses_azure_endpoint_deployment_and_api_version() -> None:
    settings = Settings(
        llm_provider="azure_openai",
        llm_api_key="test-key",
        llm_model="gpt-4o-mini",
        azure_openai_endpoint="https://triagent.openai.azure.com/",
        azure_openai_deployment="triage-gpt",
        azure_openai_api_version="2024-10-21",
    )

    options = llm_client_options(settings)
    model = create_chat_model(settings)

    assert options == {
        "api_key": "test-key",
        "azure_endpoint": "https://triagent.openai.azure.com/",
        "azure_deployment": "triage-gpt",
        "api_version": "2024-10-21",
    }
    assert isinstance(model, AzureChatOpenAI)
    assert model.deployment_name == "triage-gpt"
    assert model.azure_endpoint == "https://triagent.openai.azure.com/"
    assert model.openai_api_version == "2024-10-21"
    assert model.model_name == "gpt-4o-mini"


def test_azure_openai_settings_fail_fast_when_endpoint_configuration_is_incomplete() -> None:
    with pytest.raises(ValueError, match="AZURE_OPENAI_ENDPOINT"):
        Settings(
            llm_provider="azure_openai",
            llm_api_key="test-key",
            llm_model="gpt-4o-mini",
        )


def test_openai_compatible_settings_require_a_base_url_when_enabled_with_a_key() -> None:
    with pytest.raises(ValueError, match="LLM_BASE_URL"):
        Settings(llm_provider="openai_compatible", llm_api_key="test-key", llm_model="test-model")


def test_direct_openai_settings_reject_an_accidental_compatible_base_url() -> None:
    with pytest.raises(ValueError, match="LLM_BASE_URL"):
        Settings(
            llm_provider="openai",
            llm_api_key="test-key",
            llm_model="test-model",
            llm_base_url="https://llm.example.test/v1",
        )


def test_azure_openai_settings_reject_an_accidental_compatible_base_url() -> None:
    with pytest.raises(ValueError, match="LLM_BASE_URL"):
        Settings(
            llm_provider="azure_openai",
            llm_api_key="test-key",
            llm_model="gpt-4o-mini",
            llm_base_url="https://llm.example.test/v1",
            azure_openai_endpoint="https://triagent.openai.azure.com/",
            azure_openai_deployment="triage-gpt",
            azure_openai_api_version="2024-10-21",
        )
