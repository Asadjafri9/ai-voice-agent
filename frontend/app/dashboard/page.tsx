"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

type Summary = { calls_today: number; appointments_today: number; recent_calls: unknown[] };

export default function Dashboard() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const me = await fetch(`${apiUrl}/auth/me`, { credentials: "include" });
        if (me.status === 401) { router.replace("/"); return; }
        if (!me.ok) throw new Error("Unable to verify your session.");
        const user = await me.json();
        setEmail(user.email);
        const response = await fetch(`${apiUrl}/dashboard/summary`, { credentials: "include" });
        if (!response.ok) throw new Error("Unable to load dashboard data.");
        setSummary(await response.json());
      } catch {
        setError("The backend is unavailable. Start FastAPI and refresh this page.");
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, [router]);

  async function logout() {
    await fetch(`${apiUrl}/auth/logout`, { method: "POST", credentials: "include" });
    router.replace("/");
  }

  return <main className="dashboard shell">
    <section className="card">
      <div className="dashboard-header"><div><p className="eyebrow">HVAC AI VOICE AGENT</p><h1>Dashboard</h1></div><button className="secondary" onClick={logout}>Log out</button></div>
      <p className="muted">Signed in as {email || "…"}</p>
      {loading && <p className="message">Loading dashboard…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!loading && !error && <><div className="metrics"><div><span>Calls today</span><strong>{summary?.calls_today ?? 0}</strong></div><div><span>Appointments</span><strong>{summary?.appointments_today ?? 0}</strong></div></div><p className="message">The dashboard is ready. Call and appointment ingestion will be added in the next MVP story.</p></>}
    </section>
  </main>;
}
