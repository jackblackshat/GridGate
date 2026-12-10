FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml ./
COPY gridgate ./gridgate
RUN pip install .

COPY alembic.ini ./
COPY alembic ./alembic
COPY scripts ./scripts

RUN useradd --create-home gridgate && mkdir -p /app/data && chown gridgate /app/data
USER gridgate

EXPOSE 8000
# Migrations run on application start-up (see gridgate/main.py).
CMD ["uvicorn", "gridgate.main:app", "--host", "0.0.0.0", "--port", "8000"]
