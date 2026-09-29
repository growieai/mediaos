import type { MetadataRoute } from "next";
import { legalIdentity, policies } from "./policies/content";
export default function sitemap(): MetadataRoute.Sitemap {
  return ["", "/pricing", ...policies.map(policy => `/${policy.slug}`)].map(path => ({ url: `https://mediaos.growie.ai${path}`, lastModified: legalIdentity.updated, changeFrequency: "monthly", priority: path === "" ? 1 : path === "/pricing" ? 0.8 : 0.3 }));
}
