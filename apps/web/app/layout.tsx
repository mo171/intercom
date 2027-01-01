import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import localFont from "next/font/local";
import { ThemeProvider } from "@/components/theme-provider";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Geist Pixel with its touching squares merged into outlines. The original stores each
// one as a shape of its own, 433,000 points in all, and the first layout of every page
// spent 0.6 s on them. It looks the same.
const geistPixel = localFont({
  src: "./fonts/geist-pixel-latin.woff2",
  variable: "--font-pixel",
  weight: "400",
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: "MovinDesk",
  description: "Customer support chat with an AI agent that knows its limits.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${geistPixel.variable} h-full antialiased`}
      // Lets Next.js jump to the top of a new page instead of scrolling there.
      data-scroll-behavior="smooth"
      suppressHydrationWarning
    >
      <body className="flex min-h-full flex-col" suppressHydrationWarning>
        <ThemeProvider
          attribute="class"
          defaultTheme="system"
          enableSystem
          disableTransitionOnChange
        >
          {children}
        </ThemeProvider>
      </body>
    </html>
  );
}
