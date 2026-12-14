import type { MetadataRoute } from "next";

export const dynamic = "force-dynamic";

interface ToolItem {
  slug: string;
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000").replace(/\/$/, "");
  const apiBase = (
    process.env.INTERNAL_API_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/$/, "");

  const entries: MetadataRoute.Sitemap = [
    { url: `${siteUrl}/`, changeFrequency: "weekly", priority: 1.0 },
    { url: `${siteUrl}/pricing`, changeFrequency: "weekly", priority: 0.85 },
    { url: `${siteUrl}/batch`, changeFrequency: "monthly", priority: 0.7 },
  ];

  try {
    const res = await fetch(`${apiBase}/api/tools`, { cache: "no-store" });
    if (res.ok) {
      const data = (await res.json()) as { tools?: ToolItem[] };
      for (const tool of data.tools || []) {
        entries.push({
          url: `${siteUrl}/tools/${tool.slug}`,
          changeFrequency: "weekly",
          priority: 0.9,
        });
      }
    }
  } catch {
    // Return base routes if API is offline during build
  }

  return entries;
}
