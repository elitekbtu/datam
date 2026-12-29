# The official image carries about 2.5 GB of GPU libraries; a CPU-only server does not need them.
FROM ubuntu:24.04

ARG OLLAMA_VERSION=0.40.26
ARG TARGETARCH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 zstd \
    && curl -fsSL --speed-limit 50000 --speed-time 60 "https://github.com/ollama/ollama/releases/download/v${OLLAMA_VERSION}/ollama-linux-${TARGETARCH}.tar.zst" \
        | tar --zstd -x -C /usr --wildcards \
            --exclude='*cuda*' --exclude='*vulkan*' --exclude='*rocm*' --exclude='*mlx*' --exclude='*jetpack*' \
    && rm -rf /var/lib/apt/lists/*

ENV OLLAMA_HOST=0.0.0.0:11434

ENTRYPOINT ["ollama"]
CMD ["serve"]
