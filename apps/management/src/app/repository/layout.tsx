import type { Metadata } from "next";
import type { PropsWithChildren } from "react";

const title = "Member repository | TYB IGRCC";
const description = "Find TYB International Golf & Country Club members, their membership and handicap.";
const images = [{ url: "/og-image.png", width: 1200, height: 630, alt: "TYB International Golf & Country Club" }];

export const metadata: Metadata = {
  title,
  description,
  openGraph: { title, description, images },
  twitter: { card: "summary_large_image", title, description, images: ["/og-image.png"] },
};

export default function RepositoryLayout({ children }: PropsWithChildren) {
  return children;
}
