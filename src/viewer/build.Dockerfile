# Builds slide-viewer for Linux and Windows. The program works on Linux systems not older than this image
FROM ubuntu:22.04
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gcc libwebkit2gtk-4.1-dev mingw-w64 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=rust:1.100.1-bookworm /usr/local/cargo /usr/local/cargo
COPY --from=rust:1.100.1-bookworm /usr/local/rustup /usr/local/rustup
ENV RUSTUP_HOME=/usr/local/rustup PATH=/usr/local/cargo/bin:$PATH
RUN CARGO_HOME=/usr/local/cargo rustup target add x86_64-pc-windows-gnu
# Collects the licenses of the libraries
RUN curl -fsSL https://github.com/EmbarkStudios/cargo-about/releases/download/0.9.3/cargo-about-0.9.3-x86_64-unknown-linux-musl.tar.gz -o /tmp/about.tar.gz \
    && echo "3ad1e94ea1e63d69d1961f4fb15ccbbe9575d906111f96d2cb4dce6df48f71b4  /tmp/about.tar.gz" | sha256sum --check \
    && tar -xzf /tmp/about.tar.gz -C /usr/local/bin --strip-components 1 --wildcards '*/cargo-about' && rm /tmp/about.tar.gz
ENV CARGO_HOME=/cache/cargo CARGO_TARGET_DIR=/cache/target
WORKDIR /src
