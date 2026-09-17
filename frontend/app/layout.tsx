import "./globals.css";

export const metadata = { title: "HVAC AI Voice Agent", description: "Demo dashboard" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
