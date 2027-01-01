FROM docker.io/library/python:3.13-slim-trixie
# libgomp and Vulkan are for llama.cpp. NVIDIA's libraries come from the driver of the host and on first use.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libvulkan1 mesa-vulkan-drivers \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --no-compile -r requirements.txt
COPY modelhub modelhub
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "modelhub"]
