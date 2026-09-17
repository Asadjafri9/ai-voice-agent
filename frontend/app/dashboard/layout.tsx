"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { Sidebar } from "@/components/sidebar";
import { ToastProvider } from "@/components/toaster";
import { Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import type { Session } from "@/types";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    api
      .get<Session>("/auth/me")
      .then(setSession)
      .catch(() => router.replace("/"))
      .finally(() => setChecking(false));
  }, [router]);

  if (checking || !session) {
    return (
      <div className="flex min-h-screen">
        <div className="hidden w-60 bg-sidebar md:block" />
        <main className="flex-1 p-6">
          <Skeleton className="mb-4 h-8 w-48" />
          <Skeleton className="h-40 w-full" />
        </main>
      </div>
    );
  }

  return (
    <ToastProvider>
      <div className="flex min-h-screen">
        <Sidebar businessName={session.business_name} />
        <main className="min-w-0 flex-1">
          <div className="mx-auto w-full max-w-6xl p-4 pt-16 md:p-8 md:pt-8">{children}</div>
        </main>
      </div>
    </ToastProvider>
  );
}
