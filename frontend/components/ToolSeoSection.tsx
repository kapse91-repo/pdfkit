import Link from "next/link";
import { ArrowRight, BookOpen, HelpCircle, Layers } from "lucide-react";
import { ToolMetadata } from "@/lib/api";
import { getCategoryLabel, t } from "@/lib/i18n";

export function ToolSeoSection({
  tool,
  relatedTools,
}: {
  tool: ToolMetadata;
  relatedTools: ToolMetadata[];
}) {
  const acceptsLabel = tool.accepts.map((ext) => ext.toUpperCase()).join(", ");
  const optionsCount = String(tool.options.length);
  const categoryLabel = getCategoryLabel(tool.category, "en");

  const steps = [
    {
      title: t("seo.step1Title", undefined, "en"),
      body: t("seo.step1Body", { accepts: acceptsLabel, title: tool.title }, "en"),
    },
    {
      title: t("seo.step2Title", undefined, "en"),
      body: t("seo.step2Body", { title: tool.title, optionsCount }, "en"),
    },
    {
      title: t("seo.step3Title", undefined, "en"),
      body: t("seo.step3Body", { title: tool.title }, "en"),
    },
  ];

  const faqs = [
    {
      q: t("seo.faq1Q", { title: tool.title }, "en"),
      a: t("seo.faq1A", { title: tool.title, accepts: acceptsLabel }, "en"),
    },
    {
      q: t("seo.faq2Q", { title: tool.title }, "en"),
      a: t("seo.faq2A", undefined, "en"),
    },
    {
      q: t("seo.faq3Q", { title: tool.title }, "en"),
      a: t("seo.faq3A", { title: tool.title }, "en"),
    },
  ];

  return (
    <section className="mx-auto max-w-3xl space-y-6 px-4 pb-12 sm:px-6">
      {/* How-To Guide */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
          <BookOpen className="h-4 w-4 text-brand-500" />
          {t("seo.howToTitle", { title: tool.title }, "en")}
        </h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          {steps.map((step) => (
            <div key={step.title} className="rounded-xl bg-slate-50 p-4">
              <h3 className="text-xs font-bold text-slate-900">{step.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{step.body}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Tool FAQ */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
          <HelpCircle className="h-4 w-4 text-brand-500" />
          {t("seo.faqTitle", { title: tool.title }, "en")}
        </h2>
        <div className="mt-4 divide-y divide-slate-100">
          {faqs.map((faq) => (
            <div key={faq.q} className="py-3 first:pt-0 last:pb-0">
              <h3 className="text-xs font-bold text-slate-900">{faq.q}</h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{faq.a}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Related Category Tools */}
      {relatedTools.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <Layers className="h-4 w-4 text-brand-500" />
            {t("seo.relatedTitle", { category: categoryLabel }, "en")}
          </h2>
          <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
            {relatedTools.map((rel) => (
              <Link
                key={rel.slug}
                href={`/tools/${rel.slug}`}
                className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-xs transition hover:border-brand-500/40 hover:bg-brand-50/40"
              >
                <div className="min-w-0 pr-2">
                  <p className="truncate font-semibold text-slate-900">{rel.title}</p>
                  <p className="truncate text-[11px] text-slate-500">{rel.description}</p>
                </div>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              </Link>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
