import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://mediaos.growie.ai"),
  title: "Media OS · Your AI creator team",
  description: "Build a distinctive AI creator. Bring research, content and human review together in one accountable workspace. Explore the Media OS invited pilot.",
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
