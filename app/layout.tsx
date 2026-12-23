import type { Metadata } from "next";
import { Crete_Round, Geist_Mono } from "next/font/google";
import "./globals.css";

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
      className={`${creteRound.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
