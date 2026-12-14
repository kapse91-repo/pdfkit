import type { Metadata } from "next";
import { Footer } from "@/components/Footer";
import { LocaleProvider } from "@/components/LocaleProvider";
import { Navbar } from "@/components/Navbar";
import { ThemeProvider } from "@/components/ThemeProvider";
import { t } from "@/lib/i18n";
import "./globals.css";

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: `${t("app.name")} — ${t("app.tagline")}`,
    template: `%s | ${t("app.name")}`,
  },
  description: t("home.heroSubtitle"),
  keywords: [
    "PDF tools",
    "merge PDF",
    "compress PDF",
    "OCR Hindi English",
    "passport photo resize 50kb",
    "PDF to Word",
    "PDFKit",
  ],
  openGraph: {
    title: `${t("app.name")} — ${t("app.tagline")}`,
    description: t("home.heroSubtitle"),
    type: "website",
    siteName: t("app.name"),
  },
  twitter: {
    card: "summary_large_image",
    title: `${t("app.name")} — ${t("app.tagline")}`,
    description: t("home.heroSubtitle"),
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="flex min-h-screen flex-col bg-slate-50 text-slate-900 antialiased">
        <ThemeProvider>
          <LocaleProvider>
            <Navbar />
            <main className="flex-1">{children}</main>
            <Footer />
          </LocaleProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
