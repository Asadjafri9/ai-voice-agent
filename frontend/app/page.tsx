"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Phone } from "lucide-react";
import { Button, Card, CardContent, CardHeader, CardTitle, Field, Input } from "@/components/ui";
import { api, ApiRequestError } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setMessage("");
    try {
      await api.post("/auth/login", { email, password });
      router.replace("/dashboard");
    } catch (err) {
      setMessage(
        err instanceof ApiRequestError ? err.message : "The backend is unavailable. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="items-center text-center">
          <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-primary/10">
            <Phone className="h-5 w-5 text-primary" aria-hidden />
          </div>
          <CardTitle className="text-xl">CoolAir AI Receptionist</CardTitle>
          <p className="text-sm text-muted-foreground">Sign in to the admin dashboard</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <Field label="Email" htmlFor="email">
              <Input
                id="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </Field>
            <Field label="Password" htmlFor="password">
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </Field>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
          {message && (
            <p className="mt-4 text-center text-sm text-destructive" role="alert">
              {message}
            </p>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
