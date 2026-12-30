FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSWERPATCH_DB=/data/answerpatch.db
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY docker-entrypoint.sh ./
RUN python -m pip install --no-cache-dir . && chmod +x docker-entrypoint.sh && mkdir -p /data
EXPOSE 8501 8000
CMD ["./docker-entrypoint.sh"]
