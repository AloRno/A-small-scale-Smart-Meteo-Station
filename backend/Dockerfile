FROM python:3.12-slim

# uv to install from the same uv.lock that the host uses
COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/

WORKDIR /srv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY backend/app ./app
COPY backend/templates ./templates
COPY backend/static ./static

EXPOSE 5000
CMD ["uv", "run", "--no-sync", "gunicorn", "--bind", "0.0.0.0:5000", "--threads", "8", "app:create_app()"]
