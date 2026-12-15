import type { MetadataRoute } from "next";

const DISALLOWED_PATHS = [
  "/repository",
  "/dashboard",
  "/accounts",
  "/rounds",
  "/scorecards",
  "/tournaments",
  "/tee-times",
  "/memberships",
  "/members",
  "/payments",
  "/settings",
];

export default function robots(): MetadataRoute.Robots {
  const siteUrl =
    process.env.NEXT_PUBLIC_SITE_URL ??
    process.env.NEXT_PUBLIC_APP_URL ??
    process.env.VERCEL_URL ??
    "https://example.com";
  const normalizedSiteUrl = siteUrl.startsWith("http") ? siteUrl : `https://${siteUrl}`;

  return {
    rules: [
      {
        userAgent: "*",
        disallow: DISALLOWED_PATHS,
      },
    ],
    sitemap: `${normalizedSiteUrl.replace(/\/$/, "")}/sitemap.xml`,
  };
}

