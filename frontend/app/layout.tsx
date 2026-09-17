import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CoolAir AI Receptionist",
  description: "Admin dashboard for the HVAC AI voice receptionist",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
