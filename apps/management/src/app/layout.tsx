import type { Metadata, Viewport } from "next";
import { Geist_Mono, Inter } from "next/font/google";
import "./globals.css";
import "./admin-workspace.css";
import "./admin-overlays.css";
import "./golf-workspace.css";
import { QueryProvider } from "./providers";
import { ServiceWorker } from "@/components/service-worker";

// Inter: the same clean, highly legible face as the golfer app.
const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const SITE = "TYB International Golf & Country Club";
const DESCRIPTION =
  "TYB International Golf & Country Club: book tee times, manage your membership and follow live scores.";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://admin.tybigrcc.ng"),
  title: "TYB IGRCC",
  description: DESCRIPTION,
  applicationName: "TYB IGRCC Admin",
  openGraph: {
    type: "website",
    siteName: SITE,
    title: SITE,
    description: DESCRIPTION,
    locale: "en_NG",
    images: [{ url: "/og-image.png", width: 1200, height: 630, alt: SITE }],
  },
  twitter: { card: "summary_large_image", title: SITE, description: DESCRIPTION, images: ["/og-image.png"] },
  appleWebApp: { capable: true, title: "TYB Admin", statusBarStyle: "default" },
  icons: { apple: "/icons/apple-touch-icon.png" },
};

export const viewport: Viewport = {
  themeColor: "#14532d",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className={`${inter.variable} ${geistMono.variable} antialiased`}
      >
        <QueryProvider>{children}</QueryProvider>
        <ServiceWorker />
      </body>
    </html>
  );
}
