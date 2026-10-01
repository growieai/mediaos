import type { Metadata } from "next";
import "./globals.css";
import "./studio/influencer-setup.css";
import "./studio/creator-journey.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://mediaos.growie.ai"),
  title: "Create your AI influencer · Media OS",
  description: "Build a digital presence for your business or your clients. Meet Media OS: AI influencer identities, content creation and a path to approved social publishing. Explore early access.",
  applicationName: "Media OS",
  openGraph: { type: "website", siteName: "Media OS", locale: "en_US" },
  twitter: { card: "summary_large_image" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
      </body>
    </html>
  );
}
