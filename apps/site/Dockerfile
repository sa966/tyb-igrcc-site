# TYB IGRCC website and CMS. Build: docker build -t tyb-site .
# Run:  docker run -p 3100:3100 -v tyb-data:/data -e DATA_DIR=/data \
#         -e CMS_PASSWORD=... -e SESSION_SECRET=... -e SITE_URL=https://example.org tyb-site
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production PORT=3100 HOSTNAME=0.0.0.0 DATA_DIR=/data
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
# First run seeds /data from the shipped content and uploads; after that the volume is the source of truth.
COPY --from=build /app/data /app/data-seed
RUN mkdir -p /data && chown -R node:node /data /app
USER node
VOLUME /data
EXPOSE 3100
CMD ["sh", "-c", "[ -f /data/content.json ] || cp -R /app/data-seed/. /data/; exec node server.js"]
