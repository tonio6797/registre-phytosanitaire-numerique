# Le front construit est le même pour toutes les architectures : inutile de l'émuler.
FROM --platform=$BUILDPLATFORM node:26-slim AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim AS dependances
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN UV_LINK_MODE=copy uv sync --frozen --no-dev --no-cache --compile-bytecode

FROM python:3.14-slim
RUN useradd --uid 1000 --create-home registre && install -d -o registre -g registre /data
WORKDIR /app
COPY --from=dependances /app/.venv /app/.venv
# Porte le numéro de version, lu au démarrage.
COPY backend/pyproject.toml ./
COPY backend/app ./app
COPY --from=front /front/dist /front
COPY docker/registre /usr/local/bin/registre
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    REGISTRE_ADRESSE=0.0.0.0 \
    REGISTRE_DONNEES=/data \
    REGISTRE_FRONT=/front
# Démarre en root le temps de lire à qui appartient /data, puis abandonne ce droit.
VOLUME /data
EXPOSE 8000
# Sans lancer Python : trop lent sur un petit processeur, l'image semblait en panne.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s \
    CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/8000 && printf 'GET /healthz HTTP/1.0\\r\\n\\r\\n' >&3 && head -n 1 <&3 | grep -q ' 200 '"]
CMD ["registre", "servir"]
