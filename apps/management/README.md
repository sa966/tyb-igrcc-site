# TYB Management Dashboard

Management dashboard for the GolfApp platform, built with Next.js App Router, Tailwind CSS, ShadCN UI and React Query.

## Prerequisites

- Node.js 20+
- npm 10+
- Copy environment variables from `env.example` to `.env.local` for local development or `.env.production` for deployment/containers.

## Local Development

Install dependencies and start the dev server:

```bash
npm install
npm run dev
```

Visit `http://localhost:3000` in your browser.

## Linting

```bash
npm run lint
```

## Docker Deployment

1. Ensure all runtime environment variables are available at build or container runtime (for example via `.env.production` or Docker secrets).
2. Build the production image:

```bash
docker build -t tyb-dashboard .
```

3. Create a `.env.production` file (based on `env.example`) with your API URLs and other runtime settings.

4. Run the container:

```bash
docker run --env-file .env.production -p 3000:3000 tyb-dashboard
```

The app will be available at `http://localhost:3000`.

### Notes

- The multi-stage Docker build compiles the Next.js app and installs only production dependencies in the final image.
- Set `PORT` in your environment if you need the server to bind to a different port; expose the same port when running the container (the included `docker-compose.yml` maps to `3002`).
- Disable Next.js telemetry if required by setting `NEXT_TELEMETRY_DISABLED=1` (already applied inside the container).