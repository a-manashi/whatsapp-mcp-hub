FROM python:3.12-slim
RUN useradd --create-home --uid 10003 appuser
WORKDIR /app
COPY pyproject.toml /app/
COPY packages /app/packages
COPY services/worker /app/services/worker
RUN pip install --no-cache-dir -e .
USER appuser
CMD ["celery", "-A", "services.worker.app.celery_app.celery_app", "worker", "--loglevel=INFO"]
