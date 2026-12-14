"use client";

import React, { createContext, useCallback, useContext, useEffect } from "react";
import { getCategoryLabel, Locale, MessageKey, t } from "@/lib/i18n";

interface LocaleContextValue {
  locale: Locale;
  tr: (key: MessageKey, vars?: Record<string, string | number>) => string;
  catLabel: (category: string) => string;
}

const LocaleContext = createContext<LocaleContextValue>({
  locale: "en",
  tr: (key, vars) => t(key, vars, "en"),
  catLabel: (cat) => getCategoryLabel(cat, "en"),
});

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    window.localStorage.removeItem("pdfkit-locale");
  }, []);

  const tr = useCallback(
    (key: MessageKey, vars?: Record<string, string | number>) => t(key, vars, "en"),
    []
  );

  const catLabel = useCallback((category: string) => getCategoryLabel(category, "en"), []);

  return (
    <LocaleContext.Provider value={{ locale: "en", tr, catLabel }}>
      {children}
    </LocaleContext.Provider>
  );
}

export function useLocale(): LocaleContextValue {
  return useContext(LocaleContext);
}
