FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSWERPATCH_DB=/data/answerpatch.db
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir .
RUN mkdir -p /data
EXPOSE 8501 8000
CMD ["streamlit", "run", "src/answerpatch/ui.py", "--server.address=0.0.0.0", "--server.port=8501"]
