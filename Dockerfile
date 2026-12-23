FROM python:3.11-slim

LABEL org.opencontainers.image.source="https://github.com/nmphuong93/CrawlITJobs"
LABEL org.opencontainers.image.description="Open-source IT job market crawler & Streamlit analytics dashboard for Can Tho, Vietnam"
LABEL org.opencontainers.image.licenses="MIT"

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml README.md requirements.txt ./
COPY src/ ./src/
COPY app/ ./app/
COPY scripts/ ./scripts/

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir --no-deps .

EXPOSE 8501

CMD ["streamlit", "run", "app/dashboard.py", "--server.port=8501", "--server.address=0.0.0.0"]
