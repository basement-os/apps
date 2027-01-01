# Models

Browse Hugging Face, install models with one click and use them in Home Assistant. The app loads them onto the GPU when they are needed and makes room when memory is short.

## First steps

1. Start the app and open its page.
2. Choose **Discover** and install a model. The app marks the version that suits your GPU.
3. Open **Settings > Voice assistants** in Home Assistant and select the new models.

On Basement OS, language models appear as conversation agents and AI tasks without any further steps. Speech models appear as speech-to-text and text-to-speech.

| Kind | Format on Hugging Face | Runs on | Used for |
| --- | --- | --- | --- |
| Text | GGUF | NVIDIA, AMD, Intel, processor | Voice assistants, AI tasks |
| Text and images | GGUF with image encoder | NVIDIA, AMD, Intel, processor | AI tasks with pictures of cameras |
| Speech to text | CTranslate2 (faster-whisper) | NVIDIA, processor | Voice assistants |
| Text to speech | Piper | processor | Voice assistants, announcements |
| Text to speech | LFM3-Omni, Chatterbox, Qwen3-TTS, Orpheus (GGUF) | NVIDIA, AMD, Intel, processor | More natural voices |
| Embeddings | GGUF | NVIDIA, AMD, Intel, processor | Other programs |

Only models marked **controls devices** can switch devices in Home Assistant.

**Install** lists the model files of a repository. If it contains different models, the app recommends none of them. The description of the author on Hugging Face says what they are for.

## Voices

| Model | Languages | Voices | License |
| --- | --- | --- | --- |
| Piper | more than 40, one per voice | one or several per file | differs, see the voice |
| LFM3-Omni 2B | 18 | female, male | LFM Open License |
| Chatterbox Multilingual | 23 | one, or your recording | MIT |
| Chatterbox Turbo | English | one, or your recording | MIT |
| Qwen3-TTS 1.7B | 10 | your recording | Apache 2.0 |
| Orpheus 3B Deutsch | German | 19 | Llama 3.2 Community License |
| Orpheus 3B English | English | 8 | Apache 2.0 |

Piper needs no GPU and answers at once. The others sound more natural and should run on a GPU, except LFM3-Omni, which is also usable on a fast processor.

Home Assistant shows every combination of language and voice under **Settings > Voice assistants**. The language and the voice in the settings of a model apply when Home Assistant does not name any. **Listen** in the same place lets you try a voice.

For a voice of your own, open the settings of a model that supports it and add an audio file with 5 to 15 seconds of clear speech. Only use voices of people who agreed. The recordings stay on your computer and are part of the backups.

The app writes numbers, times and units as words in German and English, because these models misread digits.

## Memory and priority

A model stays loaded until it was idle for 30 minutes. If a model needs more memory than is free, others leave the GPU in this order:

1. Models that are idle, lowest priority first.
2. With the same priority, the one that was not used for the longest time.

A model that is answering is never interrupted. When several requests wait for memory, the highest priority goes first. **Always keep loaded** exempts a model, so use it only for the one that has to answer at once.

Speech models are small. Give them priority 5, and a voice assistant does not wait for them.

## Speed

The app is set up for short waiting times:

- Each model runs completely on the GPU if it fits. The context is as long as memory allows, up to 32768 tokens.
- Home Assistant sends nearly the same long prompt every time. The app keeps it and reads only what changed.
- The speech model loads while you are still speaking, and a voice starts with the first sentence of the answer.
- Turbo models that guess ahead are installed if the repository contains one.

Two settings help the most: a smaller model and **Thinking: Off**. The first start of a model takes longer, because the app loads the program for your GPU (840 MB for NVIDIA, 720 MB more for speech) and the driver compiles it.

## Other programs

Port 11435 speaks the protocols of Ollama and OpenAI, including `/v1/audio/transcriptions` and `/v1/audio/speech`. The app decides about context length and memory, so it ignores `num_ctx` and `keep_alive`.

## Security

The APIs have no login by default. Set an API key if others use your network. Home Assistant needs both ports, so do not remove them. The speech port has no login at all, like every Wyoming service.

## Backups

Backups contain your settings and the list of models but not the models. The app loads them again after a restore.
