"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

    if (!email.trim() || !password) {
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
      <div className="w-full max-w-md rounded-[12px] bg-[#FFFFFF] border border-[#E4E7EC] p-6 md:p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#17202A]">
            <span
              aria-hidden="true"
              className="inline-flex h-7 w-7 items-center justify-center rounded-[8px] bg-[#315EFB] text-white text-xs font-bold"
            >
              AD
            </span>
            <span>Adaptive AI Dashboard</span>
          </div>
          <h1 className="text-2xl font-semibold text-[#17202A]">
            {mode === "login" ? "Sign in to your workspace" : "Create your workspace account"}
          </h1>
          <p className="text-sm text-[#667085]">
            Uploaded spreadsheets and generated project files are private to your account.
          </p>
        </div>

        <div className="grid grid-cols-2 rounded-[8px] bg-[#F7F8FA] p-1 border border-[#E4E7EC]">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`py-1.5 text-sm font-medium rounded-[6px] ${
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
            className={`py-1.5 text-sm font-medium rounded-[6px] ${
              mode === "register" ? "bg-[#FFFFFF] text-[#17202A] shadow-xs" : "text-[#667085]"
            }`}
          >
            Create account
          </button>
        </div>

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

          <div>
            <label htmlFor="password" className="block text-sm font-medium text-[#17202A] mb-1">
              Password
            </label>
            <input
              id="password"
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              required
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "At least 8 characters" : "Enter your password"}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
            />
          </div>

          {error && (
            <p
              role="alert"
              className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-3 py-2 text-sm text-[#C0392B]"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {submitting
              ? mode === "login"
                ? "Signing in..."
                : "Creating account..."
              : mode === "login"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>
      </div>
    </div>
  );
}
