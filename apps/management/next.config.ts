import type { NextConfig } from "next";

// Local dev against a remote API (e.g. DEV_API_PROXY=https://staging.tybigrcc.ng):
// HTTP and WebSocket requests share the console origin and its session cookie.
const devApiProxy = process.env.DEV_API_PROXY;

const securityHeaders = (frameAncestors: string) => [
  { key: "Content-Security-Policy", value: `frame-ancestors ${frameAncestors}` },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
];

const nextConfig: NextConfig = {
  agentRules: false,
  experimental: { agentUpgrade: false },
  async headers() {
    return [
      // Nothing in the console may be framed by another site (clickjacking).
      { source: "/((?!scoreboard$).*)", headers: [...securityHeaders("'none'"), { key: "X-Frame-Options", value: "DENY" }] },
      // The scoreboard is read-only and may be embedded on club screens.
      { source: "/scoreboard", headers: securityHeaders("*") },
    ];
  },
  ...(devApiProxy
    ? {
        skipTrailingSlashRedirect: true, // the API's paths end in "/"
        async rewrites() {
          return [
            { source: "/api/v1/:path(.*)", destination: `${devApiProxy}/api/v1/:path` },
            { source: "/ws", destination: `${devApiProxy}/ws` },
          ];
        },
      }
    : {}),
  images: {
    qualities: [75, 90],
    remotePatterns: [
      {
        protocol: "http",
        hostname: "41.73.6.101",
        port: "7101",
        pathname: "/public/**",
      },
      // Uploaded media (MinIO behind nginx at /s3/).
      ...["api.tybigrcc.ng", "admin.tybigrcc.ng", "staging.tybigrcc.ng", "stg-admin.tybigrcc.ng"].map((hostname) => ({
        protocol: "https" as const,
        hostname,
        pathname: "/s3/**",
      })),
    ],
  },
  output: 'standalone',
  typescript: {
    ignoreBuildErrors: false,
  },

};

export default nextConfig;
