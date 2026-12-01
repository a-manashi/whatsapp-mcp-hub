FROM python:3.12-slim
RUN useradd --create-home --uid 10002 appuser
WORKDIR /app
COPY pyproject.toml /app/
COPY packages /app/packages
COPY services/mcp /app/services/mcp
RUN pip install --no-cache-dir -e . uvicorn
USER appuser
EXPOSE 8001
CMD ["uvicorn", "services.mcp.app.main:app", "--host", "0.0.0.0", "--port", "8001"]
