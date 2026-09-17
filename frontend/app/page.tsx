"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export default function Home() {
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const router = useRouter();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("Signing in…");
    try {
      const result = await fetch(`${apiUrl}/auth/login`, {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "include",
        body: JSON.stringify({ email, password }),
      });
      const data = await result.json();
      if (result.ok) router.replace("/dashboard");
      else setMessage(data.detail ?? "Unable to sign in.");
    } catch {
      setMessage("Backend unavailable. Start FastAPI and try again.");
    }
  }

  return <main className="shell">
    <section className="card">
      <p className="eyebrow">HVAC AI VOICE AGENT</p>
      <h1>Demo dashboard</h1>
      <p className="muted">Sign in to view the receptionist activity dashboard.</p>
      <form onSubmit={handleSubmit}>
        <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        <button type="submit">Sign in</button>
      </form>
      {message && <p className="message" role="status">{message}</p>}
    </section>
  </main>;
}
