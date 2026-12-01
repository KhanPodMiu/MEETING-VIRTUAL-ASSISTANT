FROM mcr.microsoft.com/devcontainers/python:3.13

RUN apt-get update && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends \
    libportaudio2 \
    pulseaudio \
    pulseaudio-utils \
    libasound2-plugins \
    && printf '%s\n' 'pcm.!default { type pulse }' 'ctl.!default { type pulse }' > /etc/asound.conf \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1
