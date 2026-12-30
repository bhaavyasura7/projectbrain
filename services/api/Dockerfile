FROM python:3.11.14-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt requirements-migrations.txt ./
RUN pip install --no-cache-dir -r requirements-migrations.txt
COPY projectbrain ./projectbrain
COPY alembic.ini ./
COPY migrations ./migrations
RUN useradd --create-home --uid 10001 projectbrain

# Disposable verification image, never used by the live API.
FROM base AS verification
COPY requirements-test.txt ./
RUN pip install --no-cache-dir -r requirements-test.txt
COPY tests ./tests
USER projectbrain
CMD ["sh", "-ec", "alembic upgrade head && alembic check && python -m pytest -q -p no:cacheprovider"]

# Keep the runtime as the default build target for the existing compose file.
FROM base AS runtime
USER projectbrain
EXPOSE 8000
CMD ["uvicorn", "projectbrain.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
