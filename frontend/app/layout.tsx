import type { Metadata } from "next";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { Header } from "@/components/Header";

export const metadata: Metadata = {
  title: "AQUA//SHIFT — Operations",
  description: "Autonomous continuity layer for North River Municipal Water Facility.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans text-base-100 antialiased">
        <div className="flex h-screen overflow-hidden">
          <Nav />
          <div className="flex flex-1 flex-col overflow-hidden">
            <Header />
            <main className="flex-1 overflow-y-auto bg-base-950 p-6">{children}</main>
          </div>
        </div>
      </body>
    </html>
  );
}
