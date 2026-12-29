import type { Metadata } from "next";
import { Barlow_Condensed, DM_Mono, DM_Sans } from "next/font/google";
import { TopBar } from "@/components/TopBar";
import "./globals.css";

const barlow = Barlow_Condensed({ subsets: ["latin"], weight: ["700", "800"], variable: "--font-barlow" });
const dmSans = DM_Sans({ subsets: ["latin"], variable: "--font-dm-sans" });
const dmMono = DM_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-dm-mono" });

export const metadata: Metadata = {
  title: "ShotRecall — find your five closest swings",
  description: "Pick a cricket shot from practice and find the most similar swings from earlier sessions.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${barlow.variable} ${dmSans.variable} ${dmMono.variable}`}>
      <body>
        <div className="shell">
          <TopBar />
          {children}
          <footer className="footer">
            <span>SHOTRECALL / POSE-BASED SWING SEARCH</span>
            <span>Demo clips are synthetic skeletons, not real players</span>
          </footer>
        </div>
      </body>
    </html>
  );
}
