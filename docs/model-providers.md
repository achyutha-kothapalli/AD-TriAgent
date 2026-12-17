# Model-provider configuration

The LLM is optional and server-side only. It drafts an evidence-first narrative;
it cannot change deterministic routing, declare root cause, approve a rule, or
replace the persisted human-review gate. Leave `LLM_ENABLED=false` for the
credential-free local demo.

## Supported providers

| `LLM_PROVIDER` | Required configuration | When to use it |
| --- | --- | --- |
| `openai` | `LLM_API_KEY`, `LLM_MODEL` | Direct OpenAI API. Keep `LLM_BASE_URL` empty. |
| `openai_compatible` | `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | A gateway exposing the OpenAI chat-completions contract. |
| `azure_openai` | `LLM_API_KEY`, `LLM_MODEL`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`, `AZURE_OPENAI_API_VERSION` | Azure OpenAI with a deployment-specific endpoint contract. Keep `LLM_BASE_URL` empty. |

`LLM_MODEL` identifies the underlying model for provenance and token accounting.
For Azure OpenAI, `AZURE_OPENAI_DEPLOYMENT` selects the deployed endpoint; it may
not be the same string as the underlying model name. The server validates Azure
endpoint/deployment/version fields when an Azure API key is configured and rejects
a mixed Azure `LLM_BASE_URL` configuration before any request can be made.

For backward compatibility, an existing `.env` without `LLM_PROVIDER` continues
to use `openai_compatible` when it contains `LLM_BASE_URL`; otherwise it uses
direct `openai`. New deployments should set `LLM_PROVIDER` explicitly.

## Examples

```dotenv
# Direct OpenAI
LLM_PROVIDER=openai
LLM_API_KEY=server-side-secret
LLM_MODEL=gpt-4.1-mini
LLM_ENABLED=true
```

```dotenv
# Azure OpenAI
LLM_PROVIDER=azure_openai
LLM_API_KEY=server-side-azure-secret
LLM_MODEL=gpt-4o-mini
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=triage-gpt
AZURE_OPENAI_API_VERSION=2024-10-21
LLM_ENABLED=true
```

Do not put these variables in `VITE_*`, Terraform state, source control, browser
configuration, or client requests. Supply them with the deployment platform's
secret manager. The returned case retains non-secret provider and model
provenance only when an LLM response was actually used.

## Reliability and verification

The narrator applies the existing bounded timeout and retry policy to all
providers. A timeout, rate limit, provider outage, malformed response, or disabled
model produces deterministic fallback prose; triage and the human-review gate
continue. Unit tests construct both LangChain adapters with non-routable test
values, so no cloud credentials or network calls are needed to verify this seam.

The provider must also support the structured-output request used by the narrator.
If an OpenAI-compatible gateway does not, the application safely uses deterministic
fallback prose rather than accepting free-form output. See [LLM input/output
safeguards](llm-safety.md) for the prompt allow-list and output validation rules.

For the Azure adapter parameters, see the [LangChain AzureChatOpenAI reference](https://reference.langchain.com/python/langchain-openai/chat_models/azure/AzureChatOpenAI) and [Microsoft Foundry's LangChain guide](https://learn.microsoft.com/en-us/azure/foundry/how-to/develop/langchain-models).
