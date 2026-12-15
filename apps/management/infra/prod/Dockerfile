# === Install dependencies ===
FROM node:20.17-alpine AS deps
WORKDIR /app
RUN npm install -g pnpm@10
# pnpm-workspace.yaml carries the TipTap version overrides
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

# === Build the application ===
FROM node:20.17-alpine AS builder
WORKDIR /app

# Copy deps from previous stage
COPY --from=deps /app/node_modules ./node_modules

# Copy source files
COPY . .

# Set build-time environment variables
ARG NODE_ENV=production
ARG NEXT_PUBLIC_API_BASE_URL
ARG NEXT_PUBLIC_WS_URL
ARG NEXT_PUBLIC_REPOSITORY_ACCESS_CODE
ARG NEXT_PUBLIC_STARTER_HOST

ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
ENV NEXT_PUBLIC_WS_URL=${NEXT_PUBLIC_WS_URL}
ENV NEXT_PUBLIC_REPOSITORY_ACCESS_CODE=${NEXT_PUBLIC_REPOSITORY_ACCESS_CODE}
ENV NEXT_PUBLIC_STARTER_HOST=${NEXT_PUBLIC_STARTER_HOST}
    
# Build with standalone output
RUN npm run build

# === Runtime container ===
FROM node:20.17-alpine AS runner
WORKDIR /app


# Copy build artifacts
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public


# Runtime envs (injected by compose/env_file)
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

EXPOSE 3000

CMD ["node", "server.js"]