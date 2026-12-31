# Packs the app with everything it needs, so it runs the same on every machine.
# Build it from the main folder, so it can reach app/ and web/: docker build --file deploy/Dockerfile .
# Each step is a layer. A layer is reused until it, or one above it, changes, so what changes often comes last.
FROM ghcr.io/astral-sh/uv:0.14-python3.12-trixie-slim
WORKDIR /secondlook

# Install the exact package versions from uv.lock, without the test tools.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

# Run as a normal user, not as root. This user may write only in the data folder.
RUN useradd appuser && mkdir data && chown appuser data
USER appuser

# Copy the server and the phone page.
COPY app ./app
COPY web ./web

# Start the server. It is reachable only through the https server in compose.yaml, so it trusts what that one says.
ENV PATH="/secondlook/.venv/bin:$PATH"
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000", "--forwarded-allow-ips", "*"]
