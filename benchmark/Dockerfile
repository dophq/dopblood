FROM debian:12-slim
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates nginx-light openssl python3 time \
  && rm -rf /var/lib/apt/lists/*
