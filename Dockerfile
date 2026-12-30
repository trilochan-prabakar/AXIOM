FROM python:3.12-slim
ARG INSTALL_NLI=false
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSWERPATCH_DB=/data/answerpatch.db
WORKDIR /app
COPY pyproject.toml README.md alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY docker-entrypoint.sh ./
RUN if [ "$INSTALL_NLI" = "true" ]; then python -m pip install --no-cache-dir ".[nli]"; else python -m pip install --no-cache-dir .; fi \
    && chmod +x docker-entrypoint.sh \
    && mkdir -p /data \
    && useradd --create-home --uid 10001 answerpatch \
    && chown -R answerpatch:answerpatch /app /data
USER 10001:10001
EXPOSE 8501 8000
CMD ["./docker-entrypoint.sh"]
