FROM python:3.12-slim

ARG ALCHEMY_REVISION=unknown
LABEL org.opencontainers.image.revision=$ALCHEMY_REVISION

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

ARG DEBIAN_MIRROR_HOST=deb.debian.org

RUN if [ "$DEBIAN_MIRROR_HOST" != "deb.debian.org" ]; then \
        sed -i "s|http://deb.debian.org|https://${DEBIAN_MIRROR_HOST}|g" /etc/apt/sources.list.d/debian.sources; \
    fi && \
    apt-get update && \
    apt-get install -y --no-install-recommends fonts-noto-cjk libgl1 libglib2.0-0 && \
    rm -rf /var/lib/apt/lists/*

COPY src_skeleton/requirements.txt ./requirements.txt
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN python -m pip install --index-url "$PIP_INDEX_URL" --upgrade pip && \
    python -m pip install --index-url "$PIP_INDEX_URL" -r requirements.txt

COPY scripts/fetch_v3_identity_models.py ./scripts/fetch_v3_identity_models.py
RUN python ./scripts/fetch_v3_identity_models.py --target /app/models/v3_identity

COPY document_copy.py ./document_copy.py
RUN python -c "import document_copy as dc; dc._engine()"
COPY alchemy_settlement.py ./alchemy_settlement.py
COPY alchemy_v3_wire.py ./alchemy_v3_wire.py
COPY src_skeleton/app ./app
COPY render_bridge_primary ./render_bridge_primary
COPY alchemy_creative_agent_3_0/__init__.py ./alchemy_creative_agent_3_0/__init__.py
COPY alchemy_creative_agent_3_0/app ./alchemy_creative_agent_3_0/app

EXPOSE 8017

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8017"]
