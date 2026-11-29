# Desk signer image (LIV-08): segregated single-send signing service.
# Dormant by default: started only via the `live` compose profile, never in the
# default run path. Key material arrives only through the signer's process
# environment at run time; nothing secret is baked into the image.

FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1fe13a4fa5b AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.4@sha256:9f130421e930bfbdc563c0074046663f8723158e90297d07957c0262b /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY services/desk-signer/pyproject.toml services/desk-signer/uv.lock services/desk-signer/README.md ./services/desk-signer/
COPY services/desk-signer/src ./services/desk-signer/src
RUN uv sync --frozen --no-dev --no-editable --project services/desk-signer

FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1fe13a4fa5b AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/services/desk-signer/src"
RUN useradd --system --create-home --home-dir /home/signer signer \
 && mkdir -p /app/var && chown signer:signer /app/var
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY services/desk-signer/src /app/services/desk-signer/src
USER signer
# No image-level HEALTHCHECK: the process speaks length-prefixed JSON on its
# loopback socket, and liveness for the compose path is the socket health probe.
STOPSIGNAL SIGTERM
ENTRYPOINT ["python", "-m", "desk_signer"]
