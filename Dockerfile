# syntax=docker/dockerfile:1
#
# markdown-to-pdf container image.
#
#   docker build -t markdown-to-pdf .                # runtime image
#   docker build --target test -t md2pdf-test .      # run the test suite
#   docker build --target test --build-arg PYTHON_VERSION=3.10 .
#
#   docker run --rm -u "$(id -u):$(id -g)" \
#       -v "$PWD/input:/app/input" -v "$PWD/output:/app/output" \
#       markdown-to-pdf

# ── Base: Python + WeasyPrint's native libraries + fonts ─────────────
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim AS base

# XDG_CACHE_HOME keeps the font cache writable even when the container
# runs with an arbitrary --user.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    XDG_CACHE_HOME=/tmp/.cache

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        fonts-dejavu-core \
        fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

# ── Test: full test suite in a clean Linux environment ───────────────
FROM base AS test
COPY tests ./tests
COPY examples ./examples
RUN pip install --editable ".[dev]" \
    && ruff check src tests \
    && mypy \
    && pytest -p no:cacheprovider

# ── Runtime (default target) ─────────────────────────────────────────
FROM base AS runtime

LABEL org.opencontainers.image.title="markdown-to-pdf" \
      org.opencontainers.image.description="Batch Markdown to PDF converter" \
      org.opencontainers.image.source="https://github.com/victorperone/markdown_to_pdf" \
      org.opencontainers.image.licenses="MIT"

RUN pip install ".[qa]" \
    && useradd --create-home --uid 1000 md2pdf \
    && mkdir --parents input output \
    && chown md2pdf:md2pdf input output

USER md2pdf

# Inside the image the project root is /app: input/ and output/ are
# resolved relative to it.
VOLUME ["/app/input", "/app/output"]

ENTRYPOINT ["md2pdf"]
CMD ["convert"]
