"use client";

import { ArrowLeft, BarChart2, KeyRound, Lock, ShieldCheck } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import chameleonLogo from "@/app/chameleonlogo.png";
import { PasswordInput } from "@/components/PasswordInput";
import { ApiError, api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register" | "forgot">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resetMessage, setResetMessage] = useState<string | null>(null);
  const [devResetUrl, setDevResetUrl] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then(() => router.replace("/"))
      .catch(() => {
        // User is not signed in; stay on login screen.
      });
  }, [router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResetMessage(null);
    setDevResetUrl(null);

    if (!email.trim()) {
      setError("Email address is required.");
      return;
    }

    if (mode === "forgot") {
      setSubmitting(true);
      try {
        const res = await api.forgotPassword(email.trim());
        setResetMessage(res.message);
        setDevResetUrl(res.dev_reset_url);
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to reach the server. Check that the backend API is running."
        );
      } finally {
        setSubmitting(false);
      }
      return;
    }

    if (!password) {
      setError("Email and password are required.");
      return;
    }
    if (mode === "register") {
      if (!fullName.trim()) {
        setError("Full name is required.");
        return;
      }
      if (password.length < 8) {
        setError("Password must be at least 8 characters.");
        return;
      }
    }

    setSubmitting(true);
    try {
      if (mode === "login") {
        await api.login({ email: email.trim(), password });
      } else {
        await api.register({
          email: email.trim(),
          full_name: fullName.trim(),
          password,
        });
      }
      router.push("/");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach the server. Check that the backend API is running.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4">
      <div className="w-full max-w-md surface-card p-6 md:p-8 space-y-6">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#667085] text-white"
            >
              <BarChart2 className="h-4 w-4" />
            </span>
            <Image
              src={chameleonLogo}
              alt="Adaptive AI Dashboard"
              priority
              className="h-12 w-auto"
            />
          </div>
          <h1 className="text-2xl font-semibold text-[#17202A] tracking-tight">
            {mode === "login"
              ? "Sign in to your workspace"
              : mode === "register"
                ? "Create your workspace account"
                : "Reset your password"}
          </h1>
          <p className="text-sm text-[#667085]">
            {mode === "forgot"
              ? "Enter your account email and we will issue a single-use password reset link."
              : "Turn operational spreadsheets, PDFs, and table images into verified dashboards and reports."}
          </p>
        </div>

        {mode !== "forgot" ? (
          <div className="grid grid-cols-2 rounded-[8px] bg-[#F7F8FA] p-1 border border-[#E4E7EC]">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`py-1.5 text-sm font-medium rounded-[6px] transition-colors ${
                mode === "login" ? "bg-[#FFFFFF] text-[#17202A] shadow-xs" : "text-[#667085]"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`py-1.5 text-sm font-medium rounded-[6px] transition-colors ${
                mode === "register" ? "bg-[#FFFFFF] text-[#17202A] shadow-xs" : "text-[#667085]"
              }`}
            >
              Create account
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
              setResetMessage(null);
              setDevResetUrl(null);
            }}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#667085] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Sign in</span>
          </button>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="full-name" className="block text-sm font-medium text-[#17202A] mb-1">
                Full name
              </label>
              <input
                id="full-name"
                type="text"
                autoComplete="name"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Umair Hassan"
                className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
              />
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-sm font-medium text-[#17202A] mb-1">
              Email address
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
            />
          </div>

          {mode !== "forgot" && (
            <div>
              <div className="flex items-center justify-between mb-1">
                <label htmlFor="password" className="block text-sm font-medium text-[#17202A]">
                  Password
                </label>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => {
                      setMode("forgot");
                      setError(null);
                      setResetMessage(null);
                      setDevResetUrl(null);
                    }}
                    className="text-xs font-medium text-[#667085] hover:underline"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <PasswordInput
                id="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                required
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "At least 8 characters" : "Enter your password"}
              />
            </div>
          )}

          {error && (
            <p
              role="alert"
              className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-3 py-2 text-sm text-[#C0392B]"
            >
              {error}
            </p>
          )}

          {resetMessage && (
            <div
              role="status"
              className="rounded-[8px] border border-[#16845B]/30 bg-[#16845B]/10 px-3 py-2.5 text-xs text-[#17202A] space-y-2"
            >
              <p className="font-medium text-[#16845B]">{resetMessage}</p>
              {devResetUrl && (
                <div className="rounded bg-white border border-[#E4E7EC] p-2 space-y-1">
                  <p className="text-[11px] font-semibold text-[#B7791F]">
                    Local Dev Verification Link (SMTP not configured):
                  </p>
                  <Link
                    href={devResetUrl.replace(/^https?:\/\/[^/]+/, "")}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#667085] hover:underline break-all"
                  >
                    <KeyRound className="h-3.5 w-3.5 shrink-0" />
                    <span>Open password reset page →</span>
                  </Link>
                </div>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-[8px] bg-[#667085] hover:bg-[#475467] px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50 transition-colors"
          >
            {submitting
              ? mode === "login"
                ? "Signing in..."
                : mode === "register"
                  ? "Creating account..."
                  : "Requesting reset..."
              : mode === "login"
                ? "Sign in"
                : mode === "register"
                  ? "Create account"
                  : "Send reset link"}
          </button>
        </form>

        <div className="pt-3 border-t border-[#E4E7EC] flex flex-col gap-1.5 text-xs text-[#667085]">
          <p className="inline-flex items-center gap-1.5">
            <Lock className="h-3.5 w-3.5 text-[#16845B]" />
            <span>Uploaded files are stored privately to your workspace.</span>
          </p>
          <p className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-[#667085]" />
            <span>Every calculation is deterministic and traceable to source rows.</span>
          </p>
        </div>
      </div>
    </div>
  );
}
