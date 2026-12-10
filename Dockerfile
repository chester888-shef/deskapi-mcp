FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY deskapi_mcp ./deskapi_mcp
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 mcp

USER mcp
ENV DESKAPI_URL=http://host.docker.internal:8010
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/health', timeout=2)"
CMD ["python", "-m", "deskapi_mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "8080"]
