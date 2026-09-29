import type { MetadataRoute } from "next";
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", allow: "/", disallow: ["/app", "/login", "/api/", "/v1/"] }, sitemap: "https://mediaos.growie.ai/sitemap.xml" };
}
