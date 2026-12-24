# Optional local synthetic stdio packaging; no network listener.
# Build context: repository root.
FROM node:22.16.0-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --chown=node:node plugins/school-meals/mcp/ plugins/school-meals/mcp/
COPY --chown=node:node plugins/school-meals/skills/fill-meal-attendance/scripts/validate-journal.cjs plugins/school-meals/skills/fill-meal-attendance/scripts/validate-journal.cjs
RUN mkdir -m 700 /data && chown node:node /data
USER node
ENTRYPOINT ["node","/app/plugins/school-meals/mcp/src/server.mjs"]
