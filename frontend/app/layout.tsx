import type { Metadata } from "next";
import "./globals.css";
import { Nav } from "@/components/Nav";

export const metadata: Metadata = {
  title: "GridGate",
  description: "Open-source BESS development risk, project finance and capital allocation platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex">
        <Nav />
        <main className="flex-1 min-w-0 px-6 py-5">{children}</main>
      </body>
    </html>
  );
}
