import "./style.css";
import "./landing.css";
import "./brief.css";
import { readFileSync } from "node:fs";
const appearance = readFileSync("public/appearance.js", "utf8");
export const metadata = {
  title: "ProjectBrain · From standup to next steps",
  description: "Review project decisions, work and evidence.",
  manifest: "/manifest.webmanifest",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: appearance }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
