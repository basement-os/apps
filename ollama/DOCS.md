# Ollama

Ollama runs language models such as Qwen or Gemma. NVIDIA and AMD cards are used automatically. Intel GPUs are not supported by this image, models then run on the processor.

## Use it in Home Assistant

1. Start the app.
2. Add the integration "Ollama" in Home Assistant. The address is `http://IP-OF-THE-HOST:11434`.
3. Choose a model. Home Assistant downloads it on first use.
4. Select the new conversation agent in a voice assistant.

The model should fit into the memory of the GPU completely. Otherwise parts of it run on the processor, which is many times slower.

## Security

The API has no login. Everybody in your network can use it and delete models. Remove the port on the configuration page if only other apps on the host need Ollama. They reach it at `http://HOSTNAME:11434`, the host name of the app is its identifier with `-` instead of `_`.
