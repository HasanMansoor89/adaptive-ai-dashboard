"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import type { User } from "@/lib/types";

interface AppShellProps {
  user: User;
  onSignOut: () => void;
  children: ReactNode;
}

export function AppShell({ user, onSignOut, children }: AppShellProps) {
  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#F7F8FA] text-[#17202A]">
      <aside className="w-full md:w-64 shrink-0 bg-[#FFFFFF] border-b md:border-b-0 md:border-r border-[#E4E7EC] flex flex-col justify-between">
        <div>
          <div className="px-5 py-4 border-b border-[#E4E7EC] flex items-center justify-between md:block">
            <Link
              href="/"
              className="inline-flex items-center gap-2 font-semibold text-[15px] text-[#17202A]"
            >
              <span
                aria-hidden="true"
                className="inline-flex h-7 w-7 items-center justify-center rounded-[8px] bg-[#315EFB] text-white text-xs font-bold"
              >
                AD
              </span>
              <span>Adaptive Dashboard</span>
            </Link>
            <button
              type="button"
              onClick={onSignOut}
              className="md:hidden text-xs font-medium text-[#667085] hover:text-[#17202A] px-2.5 py-1.5 rounded-[8px] border border-[#E4E7EC]"
            >
              Sign out
            </button>
          </div>

          <nav aria-label="Primary navigation" className="p-3 space-y-1">
            <Link
              href="/"
              className="flex items-center gap-2.5 px-3 py-2 rounded-[8px] text-sm font-medium bg-[#315EFB]/10 text-[#315EFB]"
            >
              <span>Workspace</span>
            </Link>
          </nav>
        </div>

        <div className="hidden md:block p-4 border-t border-[#E4E7EC] space-y-3">
          <div className="min-w-0">
            <p className="text-sm font-medium text-[#17202A] truncate">{user.full_name}</p>
            <p className="text-xs text-[#667085] truncate">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={onSignOut}
            className="w-full text-left px-3 py-2 rounded-[8px] text-sm font-medium text-[#667085] hover:text-[#17202A] hover:bg-[#F7F8FA] border border-[#E4E7EC] transition-colors"
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 p-5 md:p-8">{children}</main>
    </div>
  );
}
