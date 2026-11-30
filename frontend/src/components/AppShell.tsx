"use client";

import { BarChart2, FolderKanban, LogOut } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import chameleonLogo from "@/app/chameleonlogo.png";
import type { User } from "@/lib/types";

interface AppShellProps {
  user: User;
  onSignOut: () => void;
  children: ReactNode;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function AppShell({ user, onSignOut, children }: AppShellProps) {
  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#F7F8FA] text-[#17202A]">
      <aside className="w-full md:w-64 shrink-0 bg-[#FFFFFF] border-b md:border-b-0 md:border-r border-[#E4E7EC] flex flex-col justify-between">
        <div>
          <div className="px-5 py-4 border-b border-[#E4E7EC] flex items-center justify-between md:block">
            <Link
              href="/"
              aria-label="Adaptive AI Dashboard home"
              className="inline-flex items-center gap-2.5"
            >
              <span
                aria-hidden="true"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#315EFB] text-white"
              >
                <BarChart2 className="h-4 w-4" />
              </span>
              <Image
                src={chameleonLogo}
                alt="Adaptive AI Dashboard"
                priority
                className="h-12 w-auto"
              />
            </Link>
            <button
              type="button"
              onClick={onSignOut}
              className="md:hidden inline-flex items-center gap-1.5 text-xs font-medium text-[#667085] hover:text-[#17202A] px-2.5 py-1.5 rounded-[8px] border border-[#E4E7EC]"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
          </div>

          <nav aria-label="Primary navigation" className="p-3 space-y-1">
            <Link
              href="/"
              className="flex items-center gap-2.5 px-3 py-2 rounded-[8px] text-sm font-medium bg-[#315EFB]/10 text-[#315EFB]"
            >
              <FolderKanban className="h-4 w-4" />
              <span>Workspace</span>
            </Link>
          </nav>
        </div>

        <div className="hidden md:block p-4 border-t border-[#E4E7EC] space-y-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#315EFB]/10 text-[#315EFB] text-xs font-semibold"
            >
              {getInitials(user.full_name)}
            </span>
            <div className="min-w-0">
              <p className="text-sm font-medium text-[#17202A] truncate">{user.full_name}</p>
              <p className="text-xs text-[#667085] truncate">{user.email}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onSignOut}
            className="w-full inline-flex items-center gap-2 px-3 py-2 rounded-[8px] text-sm font-medium text-[#667085] hover:text-[#17202A] hover:bg-[#F7F8FA] border border-[#E4E7EC] transition-colors"
          >
            <LogOut className="h-4 w-4" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 p-5 md:p-8">{children}</main>
    </div>
  );
}
