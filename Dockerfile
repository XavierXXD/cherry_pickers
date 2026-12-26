FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    OUTPUT_DIR=/tmp/stock_swarm_output

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py mcp_server.py ./
COPY agents ./agents
COPY config ./config
COPY utils ./utils

RUN useradd --create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /tmp/stock_swarm_output && \
    chown -R appuser:appuser /app /tmp/stock_swarm_output

USER appuser

EXPOSE 8080

CMD ["python3", "mcp_server.py", "--transport", "streamable-http", "--host", "0.0.0.0"]
