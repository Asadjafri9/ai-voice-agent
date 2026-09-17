"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Snowflake } from "lucide-react";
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
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_0%,hsl(199_89%_88%)_0%,transparent_70%),radial-gradient(40%_40%_at_85%_80%,hsl(206_80%_90%)_0%,transparent_70%)]"
      />
      <Card className="relative w-full max-w-sm shadow-lift">
        <CardHeader className="items-center pb-2 pt-8 text-center">
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-sm">
            <Snowflake className="h-6 w-6" aria-hidden />
          </div>
          <CardTitle className="text-xl">CoolAir AI Receptionist</CardTitle>
          <p className="text-sm text-muted-foreground">Sign in to the admin dashboard</p>
        </CardHeader>
        <CardContent className="pb-8 pt-4">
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
            <Button type="submit" disabled={submitting} className="mt-1">
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
          {message && (
            <p className="mt-4 text-center text-sm font-medium text-destructive" role="alert">
              {message}
            </p>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
