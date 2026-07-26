# See backend/Dockerfile for why this defaults to the mirror.gcr.io mirror
# instead of docker.io directly; override with --build-arg BASE_IMAGE=node:20-alpine
# if your network reaches Docker Hub directly.
ARG BASE_IMAGE=mirror.gcr.io/library/node:20-alpine

FROM ${BASE_IMAGE} AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# Separate prod-only dependency install so devDependencies (eslint,
# TypeScript, ...) never end up in the runtime image — they're only
# needed to build, not to run `next start`. Deliberately NOT --omit=optional:
# Next.js ships its own required native SWC/Turbopack binaries as optional
# dependencies (platform-specific), and omitting optional deps here broke
# chunk serving in production (verified — a --omit=optional build 500'd on
# a static chunk that never got written). The one thing that trade-off
# accepts is @playwright/test/playwright riding along too (Next declares
# an optional peer dep on it for its own test-mode tooling) — it's inert
# dead weight in the image, never invoked by `next start`, not a real
# runtime exposure; see REPORT.md.
FROM ${BASE_IMAGE} AS prod-deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

FROM ${BASE_IMAGE} AS builder
WORKDIR /app
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM ${BASE_IMAGE} AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next ./.next
COPY --from=prod-deps /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./package.json

EXPOSE 3000
CMD ["npm", "run", "start"]
