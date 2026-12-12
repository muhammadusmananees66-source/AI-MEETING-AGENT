"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { setToken } from "@/lib/api";
import { Alert, LogoMark, Spinner } from "../../components/ui";

function CenteredCard({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-6">
      <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-card">
        <LogoMark className="mx-auto mb-5" />
        {children}
      </div>
    </div>
  );
}

function OAuthCallbackInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const accessToken = searchParams.get("access_token");
    if (!accessToken) {
      setError("No access token was returned from sign-in. Please try again.");
      return;
    }
    setToken(accessToken);
    router.push("/meetings");
  }, [searchParams, router]);

  if (error) {
    return (
      <CenteredCard>
        <Alert variant="error" className="text-left">
          {error}
        </Alert>
        <Link
          href="/login"
          className="mt-5 inline-block text-sm font-medium text-indigo-600 hover:text-indigo-700"
        >
          Back to sign in
        </Link>
      </CenteredCard>
    );
  }

  return (
    <CenteredCard>
      <div className="flex items-center justify-center gap-2 text-sm text-slate-500">
        <Spinner className="text-indigo-500" />
        Signing you in…
      </div>
    </CenteredCard>
  );
}

export default function OAuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <CenteredCard>
          <div className="flex items-center justify-center gap-2 text-sm text-slate-500">
            <Spinner className="text-indigo-500" />
            Loading…
          </div>
        </CenteredCard>
      }
    >
      <OAuthCallbackInner />
    </Suspense>
  );
}
