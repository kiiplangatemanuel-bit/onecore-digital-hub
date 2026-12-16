# Disposable P0 acceptance runner. Built only as an isolated Render Cron Job.
# Contains a local PostgreSQL 17 instance; it never connects to production.
FROM postgres:17-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       python3 python3-venv python3-pip build-essential libpq-dev \
       curl unzip ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://bun.sh/install | bash
ENV PATH="/root/.bun/bin:/opt/venv/bin:${PATH}"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /workspace
COPY . .

RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r apps/api/requirements.txt \
    && bun install --frozen-lockfile \
    && chmod +x .ci/run-p0-acceptance.sh

ENTRYPOINT ["/bin/bash", "-lc"]
CMD ["/workspace/.ci/run-p0-acceptance.sh"]
