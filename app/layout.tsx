import type { Metadata } from "next";
import { Crete_Round, Geist_Mono } from "next/font/google";
import "./globals.css";
import PlanProvider from "./PlanProvider";
import ThemeScript from "./ThemeScript";
import TopBar from "./TopBar";

const creteRound = Crete_Round({
  variable: "--font-crete-round",
  weight: "400",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "OnMyWay",
  description: "The calendar that gets you there on time",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning // ThemeScript sets the colour on this element
      className={`${creteRound.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <ThemeScript />
      </head>
      <body className="min-h-full flex flex-col">
        <div className="flex min-h-dvh flex-col bg-white text-ink">
          <PlanProvider>
            <TopBar />
            {children}
          </PlanProvider>
        </div>
      </body>
    </html>
  );
}
