FROM python:3.12-slim
ARG INSTALL_NLI=false
ARG INSTALL_OCR=false
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSWERPATCH_DB=/data/answerpatch.db
WORKDIR /app
COPY pyproject.toml README.md alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY docker-entrypoint.sh ./
RUN if [ "$INSTALL_OCR" = "true" ]; then apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*; fi \
    && if [ "$INSTALL_NLI" = "true" ] && [ "$INSTALL_OCR" = "true" ]; then python -m pip install --no-cache-dir ".[nli,ocr]"; \
       elif [ "$INSTALL_NLI" = "true" ]; then python -m pip install --no-cache-dir ".[nli]"; \
       elif [ "$INSTALL_OCR" = "true" ]; then python -m pip install --no-cache-dir ".[ocr]"; \
       else python -m pip install --no-cache-dir .; fi \
    && chmod +x docker-entrypoint.sh \
    && mkdir -p /data /uploads \
    && useradd --create-home --uid 10001 answerpatch \
    && chown -R answerpatch:answerpatch /app /data /uploads
USER 10001:10001
EXPOSE 8501 8000
CMD ["./docker-entrypoint.sh"]
