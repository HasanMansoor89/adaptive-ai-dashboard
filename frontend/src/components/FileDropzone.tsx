"use client";

import { useRef, useState, type DragEvent } from "react";

interface FileDropzoneProps {
  uploading: boolean;
  onFilesSelected: (files: File[]) => Promise<void>;
}

const MAX_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTS = [".csv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".webp"];

export function FileDropzone({ uploading, onFilesSelected }: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [clientNotice, setClientNotice] = useState<string | null>(null);

  async function processSelection(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);

    const oversized = files.filter((f) => f.size > MAX_BYTES);
    const badExt = files.filter((f) => {
      const lower = f.name.toLowerCase();
      return !ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
    });

    if (oversized.length > 0) {
      setClientNotice(
        `Warning: ${oversized.map((f) => f.name).join(", ")} exceeds 10 MB; the server will validate each file independently.`
      );
    } else if (badExt.length > 0) {
      setClientNotice(
        `Note: ${badExt.map((f) => f.name).join(", ")} may be rejected. Supported formats: ${ALLOWED_EXTS.join(", ")}.`
      );
    } else {
      setClientNotice(null);
    }

    await onFilesSelected(files);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    if (!uploading) {
      void processSelection(event.dataTransfer.files);
    }
  }

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`rounded-[12px] border-2 border-dashed p-6 md:p-8 text-center transition-colors bg-[#FFFFFF] ${
          dragging ? "border-[#315EFB] bg-[#315EFB]/5" : "border-[#E4E7EC]"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".csv,.xlsx,.xls,.pdf,.png,.jpg,.jpeg,.webp,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel,application/pdf,image/png,image/jpeg,image/webp"
          onChange={(e) => void processSelection(e.target.files)}
          className="sr-only"
          id="project-file-input"
          disabled={uploading}
        />

        <div className="max-w-lg mx-auto space-y-2">
          <p className="text-sm font-medium text-[#17202A]">
            Drop spreadsheets, PDFs, or table images here, or browse from your device
          </p>
          <p className="text-xs text-[#667085]">
            Supported formats:{" "}
            <span className="font-medium text-[#17202A]">
              .xlsx, .xls, .csv, .pdf, .png, .jpg, .jpeg, .webp
            </span>{" "}
            • Max 10 MB per file • Up to 10 files per batch
          </p>
          <div className="pt-2">
            <label
              htmlFor="project-file-input"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  inputRef.current?.click();
                }
              }}
              className={`inline-flex items-center justify-center rounded-[8px] px-4 py-2 text-sm font-medium text-white cursor-pointer ${
                uploading
                  ? "bg-[#667085] cursor-not-allowed"
                  : "bg-[#315EFB] hover:bg-[#244DE0]"
              }`}
            >
              {uploading ? "Uploading & validating..." : "Choose files"}
            </label>
          </div>
        </div>
      </div>

      {clientNotice && (
        <p className="text-xs text-[#B7791F] bg-[#B7791F]/10 border border-[#B7791F]/25 rounded-[8px] px-3 py-2">
          {clientNotice}
        </p>
      )}
    </div>
  );
}
