"use client";

import { ArrowLeft, BarChart2, CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/api";

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4 text-sm text-[#667085]">
          Loading reset form...
        </div>
      }
    >
      <ResetPasswordContent />
    </Suspense>
  );
}

function ResetPasswordContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (!token) {
      setError("Reset token is missing from the URL. Request a new password reset link.");
      return;
    }
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.resetPassword(token, newPassword);
      setSuccessMessage(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset password.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA] p-4">
      <div className="w-full max-w-md surface-card p-6 md:p-8 space-y-6">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2.5 text-sm font-semibold text-[#17202A]">
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#315EFB] text-white"
            >
              <BarChart2 className="h-4 w-4" />
            </span>
            <span>Adaptive AI Dashboard</span>
          </div>
          <h1 className="text-2xl font-semibold text-[#17202A] tracking-tight">
            Choose a new password
          </h1>
          <p className="text-sm text-[#667085]">
            Enter a new password of at least 8 characters for your account.
          </p>
        </div>

        {successMessage ? (
          <div className="space-y-4">
            <div
              role="status"
              className="rounded-[8px] border border-[#16845B]/30 bg-[#16845B]/10 p-4 flex items-start gap-2.5 text-sm text-[#17202A]"
            >
              <CheckCircle2 className="h-5 w-5 text-[#16845B] shrink-0 mt-0.5" />
              <p>{successMessage}</p>
            </div>
            <Link
              href="/login"
              className="w-full inline-flex items-center justify-center rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2.5 text-sm font-medium text-white"
            >
              Sign in with new password
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="new-password"
                className="block text-sm font-medium text-[#17202A] mb-1"
              >
                New password
              </label>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 8 characters"
                className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-sm bg-white"
              />
            </div>

            <div>
              <label
                htmlFor="confirm-password"
                className="block text-sm font-medium text-[#17202A] mb-1"
              >
                Confirm new password
              </label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter your password"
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
              {submitting ? "Updating password..." : "Update password"}
            </button>

            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#667085] hover:text-[#17202A]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to Sign in</span>
            </Link>
          </form>
        )}
      </div>
    </div>
  );
}
