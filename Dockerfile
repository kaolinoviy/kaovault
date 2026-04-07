# --- Agent build ---
FROM python:3.11.8-slim-bookworm AS agent

WORKDIR /app/agent

# Install system deps for healthcheck (asyncpg has no C deps)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl && \
    rm -rf /var/lib/apt/lists/*

COPY agent/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agent/ .

# Copy the Anchor IDL so the agent can interact with the program
COPY target/idl/kaovault.json /app/agent/idl/kaovault.json

# I-1 FIX: Run as non-root user to limit container escape impact.
# I-2 FIX: Add migration retry loop in entrypoint for Postgres startup races.
RUN useradd -m -r -s /bin/false agent && \
    mkdir -p /app/agent/data/models /app/agent/data/yields /home/agent/.config/solana && \
    chown -R agent:agent /app/agent /home/agent

RUN printf '#!/bin/sh\nset -e\necho "Running database migrations..."\nfor i in 1 2 3 4 5; do\n  python -m alembic upgrade head && break\n  echo "Migration attempt $i failed, retrying in 5s..."\n  sleep 5\ndone\necho "Starting agent server..."\nexec python -m uvicorn agent.main:app --host 0.0.0.0 --port 8000\n' > /app/agent/entrypoint.sh && \
    chmod +x /app/agent/entrypoint.sh

USER agent

EXPOSE 8000

CMD ["/app/agent/entrypoint.sh"]


# --- Frontend build ---
FROM node:20.19.0-bookworm-slim AS frontend-builder

WORKDIR /app/frontend
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 make g++ libudev-dev && \
    rm -rf /var/lib/apt/lists/*
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --legacy-peer-deps

COPY frontend/ .
RUN npm run build


FROM node:20.19.0-alpine AS frontend

WORKDIR /app/frontend
COPY --from=frontend-builder /app/frontend/.next/standalone ./
COPY --from=frontend-builder /app/frontend/.next/static ./.next/static
COPY --from=frontend-builder /app/frontend/public ./public

EXPOSE 3000

ENV HOSTNAME="0.0.0.0"
CMD ["node", "server.js"]
