import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "BIOAI PO Generator",
  description: "Generate Purchase Orders from vendor quotations",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <nav className="flex items-center justify-end gap-5 border-b border-gray-200 bg-white px-6 py-2 text-sm">
          <Link href="/" className="font-semibold text-gray-800 mr-auto">BIOAI PO Generator</Link>
          <Link href="/" className="text-gray-600 hover:text-sky-700">New PO</Link>
          <Link href="/pos" className="text-gray-600 hover:text-sky-700">All POs</Link>
        </nav>
        {children}
      </body>
    </html>
  );
}
