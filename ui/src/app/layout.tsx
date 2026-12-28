import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { SiteNav } from "@/components/site-nav";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-sans" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Quiet Hours — Governed Agentic Marketing",
  description:
    "Attention arbitration, typed claim grounding, and lineage revocation powered by Meko Cloud.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="min-h-screen font-sans">
        <SiteNav />
        <main>{children}</main>
        <footer className="mt-16 border-t py-6 text-center text-xs text-muted-foreground">
          Quiet Hours · ContextCon Challenge 04 · All benchmark metrics labelled [Simulated] · Live runs require Meko Cloud.
        </footer>
      </body>
    </html>
  );
}
