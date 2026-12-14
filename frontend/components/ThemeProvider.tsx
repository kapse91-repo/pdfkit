"use client";

import React, { createContext, useContext, useEffect } from "react";

interface ThemeContextValue {
  theme: "light";
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "light",
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    window.localStorage.removeItem("pdfkit-theme");
    document.documentElement.classList.remove("dark");
  }, []);

  return <ThemeContext.Provider value={{ theme: "light" }}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}
