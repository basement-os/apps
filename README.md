# Basement OS apps

Apps with GPU support for [Basement OS](https://github.com/basement-os/os). The store contains this repository by default.

| App | NVIDIA | AMD | Intel | Processor |
| --- | --- | --- | --- | --- |
| Models | yes | yes | yes (speech: processor) | yes |
| Ollama | yes | yes | no | yes |
| Faster Whisper | yes | no | no | yes |
| Open WebUI | not needed | not needed | not needed | yes |

**Models** is the easiest start: it lists models from Hugging Face, runs them for language, images and speech, and sets them up in Home Assistant. Ollama and Faster Whisper are for those who prefer the original programs.

## Format

Apps have the same [format as in Home Assistant](https://developers.home-assistant.io/docs/apps). An optional `basement.yaml` next to `config.yaml` adds what Home Assistant has no setting for:

An app gets a GPU only if it asks for one: with a section `gpu` in this file, or with `video: true` or a device below `/dev/dri` in `config.yaml`.

```yaml
gpu:
  default: true          # select a GPU automatically after the installation
  amd:                   # settings for one vendor: nvidia, amd or intel
    image: docker.io/ollama/ollama:{version}-rocm
    environment:
      HSA_OVERRIDE_GFX_VERSION: 11.0.0
option_environment:      # pass an option to the container as an environment variable
  OLLAMA_KEEP_ALIVE: keep_alive
discovery:               # announce a service as soon as the port answers
  wyoming:
    port: 10300
    config:
      uri: tcp://{host}:10300
```

Home Assistant OS ignores this file, so an app can work on both systems.
