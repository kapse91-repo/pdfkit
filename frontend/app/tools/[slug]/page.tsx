import type { Metadata } from "next";
import { ToolSeoSection } from "@/components/ToolSeoSection";
import { ToolWorkspace } from "@/components/ToolWorkspace";
import { ToolMetadata } from "@/lib/api";
import { t } from "@/lib/i18n";

async function fetchToolCatalogServer(): Promise<ToolMetadata[]> {
  const apiBase = (
    process.env.INTERNAL_API_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/$/, "");

  try {
    const res = await fetch(`${apiBase}/api/tools`, { next: { revalidate: 300 } });
    if (res.ok) {
      const data = (await res.json()) as { tools?: ToolMetadata[] };
      return data.tools || [];
    }
  } catch {
    // Fallback cleanly if API is unreachable during build
  }
  return [];
}

function buildJsonLd(tool: ToolMetadata, siteUrl: string): string {
  const acceptsLabel = tool.accepts.map((ext) => ext.toUpperCase()).join(", ");
  const graph = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "SoftwareApplication",
        name: `${tool.title} — PDFKit`,
        description: tool.description,
        url: `${siteUrl}/tools/${tool.slug}`,
        applicationCategory: "UtilitiesApplication",
        operatingSystem: "Any",
        offers: {
          "@type": "Offer",
          price: "0",
          priceCurrency: "INR",
        },
      },
      {
        "@type": "FAQPage",
        mainEntity: [
          {
            "@type": "Question",
            name: t("seo.faq1Q", { title: tool.title }, "en"),
            acceptedAnswer: {
              "@type": "Answer",
              text: t("seo.faq1A", { title: tool.title, accepts: acceptsLabel }, "en"),
            },
          },
          {
            "@type": "Question",
            name: t("seo.faq2Q", { title: tool.title }, "en"),
            acceptedAnswer: {
              "@type": "Answer",
              text: t("seo.faq2A", undefined, "en"),
            },
          },
          {
            "@type": "Question",
            name: t("seo.faq3Q", { title: tool.title }, "en"),
            acceptedAnswer: {
              "@type": "Answer",
              text: t("seo.faq3A", { title: tool.title }, "en"),
            },
          },
        ],
      },
    ],
  };
  return JSON.stringify(graph).replace(/</g, "\\u003c");
}

export async function generateMetadata({
  params,
}: {
  params: { slug: string };
}): Promise<Metadata> {
  const catalog = await fetchToolCatalogServer();
  const found = catalog.find((item) => item.slug === params.slug);
  if (found) {
    return {
      title: `${found.title} — Free Online PDF Tool`,
      description: found.description,
      alternates: {
        canonical: `/tools/${found.slug}`,
      },
      openGraph: {
        title: `${found.title} | PDFKit`,
        description: found.description,
      },
    };
  }

  return {
    title: params.slug.replaceAll("-", " "),
  };
}

export default async function DynamicToolPage({
  params,
}: {
  params: { slug: string };
}) {
  const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000").replace(/\/$/, "");
  const catalog = await fetchToolCatalogServer();
  const tool = catalog.find((item) => item.slug === params.slug) ?? null;
  const relatedTools = tool
    ? catalog
        .filter((item) => item.category === tool.category && item.slug !== tool.slug)
        .slice(0, 6)
    : [];

  return (
    <>
      {tool && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: buildJsonLd(tool, siteUrl) }}
        />
      )}
      <ToolWorkspace slug={params.slug} />
      {tool && <ToolSeoSection tool={tool} relatedTools={relatedTools} />}
    </>
  );
}
