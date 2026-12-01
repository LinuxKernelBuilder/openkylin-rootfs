FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b
RUN apt-get update -o APT::Update::Error-Mode=any \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ca-certificates curl gpgv mmdebstrap python3 sudo \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
CMD ["./build.sh"]
