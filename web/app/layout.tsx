import type { ReactNode } from "react";

export const metadata = {
  title: "Airline Operations Intelligence",
  description: "Operational Risk Intelligence System — MVP",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          fontFamily:
            "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
          background: "#0b1020",
          color: "#e7ecf3",
        }}
      >
        {children}
      </body>
    </html>
  );
}
