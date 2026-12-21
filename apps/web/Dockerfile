# syntax=docker/dockerfile:1

FROM node:26-alpine AS builder

RUN corepack enable && corepack prepare pnpm@11.13.0 --activate

WORKDIR /app
COPY .node-version package.json pnpm-workspace.yaml pnpm-lock.yaml biome.json ./
COPY apps/web/package.json ./apps/web/package.json

RUN pnpm install --frozen-lockfile

COPY apps/web ./apps/web
RUN pnpm --filter @salomon/web build

FROM nginxinc/nginx-unprivileged:1.31-alpine AS runtime

COPY --from=builder /app/apps/web/dist /usr/share/nginx/html
EXPOSE 8080
