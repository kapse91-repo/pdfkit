"use client";

import { useLocale } from "@/components/LocaleProvider";

export function Footer() {
  const { tr } = useLocale();
  return (
    <footer className="border-t border-slate-200 py-5 text-center text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
      {tr("app.footer")}
    </footer>
  );
}
