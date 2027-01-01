# Faster Whisper (GPU)

Turns speech into text for voice assistants. With an NVIDIA card the app uses the CUDA image, otherwise the processor.

The first start downloads the model. Home Assistant then discovers the service on its own. Accept it under Settings > Devices & services and select it in your voice assistant.

A short voice command takes well under a second with a GPU, even with large models such as `turbo`.
