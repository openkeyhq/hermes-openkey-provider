# OpenKey provider for Hermes Agent

Use [OpenKey](https://openkey.ai) models in [Hermes Agent](https://github.com/NousResearch/hermes-agent)
with one OpenKey API key. Models from OpenAI, Anthropic, Google, DeepSeek and more, plus your own
provider keys (BYOK), are available through one OpenAI-compatible endpoint.

## Install

```bash
hermes plugins install openkeyhq/hermes-openkey-provider
hermes model            # pick "OpenKey", paste your key, pick a model
```

Get a key at <https://openkey.ai/console/keys>. Hermes stores it as `OPENKEY_API_KEY`.

## What the plugin does

- Registers the `openkey` provider (aliases `openkey-ai`, `openkey.ai`) at `https://api.openkey.ai/v1`.
- Lists the models your key can reach from OpenKey's `GET /v1/models`. It offers only text models
  that take tools, because every Hermes turn carries tool schemas. Speech, embedding and image models
  are left out.
- Gives Hermes each model's context window and its tool, vision and reasoning support from the same
  response, since OpenKey is not listed on models.dev.

It adds no tools, hooks or background work. Requests go to OpenKey through Hermes' own client.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENKEY_API_KEY` | none | Your OpenKey API key (`sk-ok-…`) |
| `OPENKEY_HERMES_BASE_URL` | `https://api.openkey.ai/v1` | Another OpenKey endpoint, such as a regional one, in the `/v1` form. `hermes model` saves the base URL you type here. `OPENKEY_BASE_URL`, which OpenKey's SDKs read as the API root, is not used |

One-off run without changing your default:

```bash
hermes -z "hello" --provider openkey -m openai/gpt-5-mini
```

## Development

```bash
hermes plugins validate .
python -m pytest tests      # with the Python that has Hermes installed
```

The tests start a local stand-in for `/v1/models` and make no network calls.
