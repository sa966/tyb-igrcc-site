import { ANDROID_PACKAGE, androidCertFingerprints } from "@/lib/app-links";

export const dynamic = "force-dynamic";

/** Android App Links verification. Fingerprints come from ANDROID_CERT_SHA256S. */
export function GET() {
  const body = [
    {
      relation: ["delegate_permission/common.handle_all_urls"],
      target: {
        namespace: "android_app",
        package_name: ANDROID_PACKAGE,
        sha256_cert_fingerprints: androidCertFingerprints(),
      },
    },
  ];
  return Response.json(body, { headers: { "Cache-Control": "public, max-age=3600" } });
}
