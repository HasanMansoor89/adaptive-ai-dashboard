"use client";

import { BarChart3, Check, FileSpreadsheet, FileUp, Table2 } from "lucide-react";

type ProjectTab = "overview" | "files" | "review" | "dashboard" | "reports";

interface WorkflowStepperProps {
  hasFiles: boolean;
  hasDatasets: boolean;
  mappingsConfirmed: boolean;
  hasDashboard: boolean;
  hasExports: boolean;
  activeTab: ProjectTab;
  onNavigate: (tab: ProjectTab) => void;
}

export function WorkflowStepper({
  hasFiles,
  hasDatasets,
  mappingsConfirmed,
  hasDashboard,
  hasExports,
  activeTab,
  onNavigate,
}: WorkflowStepperProps) {
  const steps: Array<{
    id: ProjectTab;
    label: string;
    detail: string;
    done: boolean;
    active: boolean;
    icon: React.ReactNode;
  }> = [
    {
      id: "files",
      label: "1. Upload",
      detail: hasFiles ? "Source files added" : "Add spreadsheets, PDFs, images",
      done: hasFiles,
      active: activeTab === "files" || (!hasFiles && activeTab === "overview"),
      icon: <FileUp className="h-3.5 w-3.5" />,
    },
    {
      id: "review",
      label: "2. Review & Confirm",
      detail: mappingsConfirmed
        ? "Schemas confirmed"
        : hasDatasets
          ? "Confirm mappings & warnings"
          : "Awaiting extraction",
      done: mappingsConfirmed,
      active: activeTab === "review",
      icon: <Table2 className="h-3.5 w-3.5" />,
    },
    {
      id: "dashboard",
      label: "3. Dashboard",
      detail: hasDashboard ? "KPIs & charts ready" : "Generate adaptive view",
      done: hasDashboard,
      active: activeTab === "dashboard",
      icon: <BarChart3 className="h-3.5 w-3.5" />,
    },
    {
      id: "reports",
      label: "4. Export & Report",
      detail: hasExports ? "Workbooks & PDFs ready" : "Excel, PDF & Gmail",
      done: hasExports,
      active: activeTab === "reports",
      icon: <FileSpreadsheet className="h-3.5 w-3.5" />,
    },
  ];

  return (
    <nav aria-label="Project workflow progress" className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
      {steps.map((step) => (
        <button
          key={step.id}
          type="button"
          onClick={() => onNavigate(step.id)}
          className={`text-left rounded-[10px] border px-3 py-2.5 transition-colors flex items-start gap-2.5 ${
            step.active
              ? "border-[#315EFB] bg-[#315EFB]/5"
              : step.done
                ? "border-[#16845B]/30 bg-[#FFFFFF] hover:border-[#16845B]/60"
                : "border-[#E4E7EC] bg-[#FFFFFF] hover:border-[#667085]/50"
          }`}
        >
          <span
            aria-hidden="true"
            className={`mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border ${
              step.done
                ? "bg-[#16845B] border-[#16845B] text-white"
                : step.active
                  ? "bg-[#315EFB] border-[#315EFB] text-white"
                  : "bg-[#F7F8FA] border-[#E4E7EC] text-[#667085]"
            }`}
          >
            {step.done ? <Check className="h-3.5 w-3.5" /> : step.icon}
          </span>
          <span className="min-w-0">
            <span className="block text-xs font-semibold text-[#17202A] truncate">
              {step.label}
            </span>
            <span className="block text-[11px] text-[#667085] truncate">{step.detail}</span>
          </span>
        </button>
      ))}
    </nav>
  );
}
