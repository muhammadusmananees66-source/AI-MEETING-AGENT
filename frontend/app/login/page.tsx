"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { getOAuthLoginUrl, login, setToken } from "@/lib/api";
import AuthShell from "../components/auth-shell";
import { Alert, Button, inputClass } from "../components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { access_token } = await login(email, password);
      setToken(access_token);
      router.push("/meetings");
    } catch (err) {
      setError(
        err instanceof Error && err.message !== "Failed to fetch"
          ? err.message
          : "Couldn't reach the server — it may be waking up. Please try again in a few seconds."
      );
      setLoading(false);
    }
  }

  async function handleOAuthClick(provider: "google" | "microsoft") {
    setError(null);
    try {
      const url = await getOAuthLoginUrl(provider);
      window.location.href = url;
    } catch (err) {
      const message = err instanceof Error ? err.message : "";
      const label = provider === "google" ? "Google" : "Microsoft";
      setError(
        !message || message.includes("not configured")
          ? `${label} sign-in isn't set up on this server yet. Please use your email and password for now.`
          : message === "Failed to fetch"
            ? "Couldn't reach the server — it may be waking up. Please try again in a few seconds."
            : message
      );
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your workspace to continue.">
      <div className="grid grid-cols-2 gap-3">
        <Button type="button" variant="secondary" onClick={() => handleOAuthClick("google")}>
          Google
        </Button>
        <Button type="button" variant="secondary" onClick={() => handleOAuthClick("microsoft")}>
          Microsoft
        </Button>
      </div>

      <div className="my-6 flex items-center gap-3">
        <div className="flex-1 border-t border-slate-200" />
        <span className="text-xs font-medium uppercase tracking-wide text-slate-400">or</span>
        <div className="flex-1 border-t border-slate-200" />
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-slate-700">
            Email
          </label>
          <input
            id="email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@company.com"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-slate-700">
            Password
          </label>
          <input
            id="password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={inputClass}
          />
        </div>
        {error && <Alert variant="error">{error}</Alert>}
        <Button type="submit" loading={loading} className="w-full">
          {loading ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <p className="mt-8 text-center text-sm text-slate-500">
        Don&apos;t have an account?{" "}
        <Link href="/register" className="font-medium text-indigo-600 hover:text-indigo-700">
          Create one
        </Link>
      </p>
    </AuthShell>
  );
}
