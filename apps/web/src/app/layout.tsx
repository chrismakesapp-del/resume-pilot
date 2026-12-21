import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "ResumePilot AI — Factual AI Resume Tailoring & Application Tracker",
  description:
    "Multi-profile ATS resume tailoring, Chrome extension direct upload, and interview preparation platform.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
