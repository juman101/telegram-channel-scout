FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --all-extras
COPY src ./src
COPY examples ./examples
RUN uv sync --frozen --no-dev --all-extras
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home scout
USER scout
EXPOSE 8000
CMD ["uvicorn", "scout.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
