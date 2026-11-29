"use client";

import {
  CheckCircle2,
  Mail,
  Paperclip,
  Send,
  ShieldCheck,
  Unplug,
} from "lucide-react";
import { useState } from "react";
import { api, formatUtcToLocal } from "@/lib/api";
import type { EmailDelivery, ExportRecord, GmailIntegrationStatus } from "@/lib/types";

interface EmailReviewPanelProps {
  projectId: string;
  projectName: string;
  gmailStatus: GmailIntegrationStatus | null;
  exportsList: ExportRecord[];
  deliveries: EmailDelivery[];
  onGmailStatusChanged: (next: GmailIntegrationStatus) => void;
  onDeliveryChanged: (delivery: EmailDelivery) => void;
}

export function EmailReviewPanel({
  projectId,
  projectName,
  gmailStatus,
  exportsList,
  deliveries,
  onGmailStatusChanged,
  onDeliveryChanged,
}: EmailReviewPanelProps) {
  const [recipientsRaw, setRecipientsRaw] = useState("");
  const [subject, setSubject] = useState(`${projectName} — Status Report`);
  const [body, setBody] = useState(
    `Hello,\n\nPlease find the latest report and aligned data for ${projectName} attached.\n`
  );
  const [attachmentIds, setAttachmentIds] = useState<string[]>([]);
  const [activeDraft, setActiveDraft] = useState<EmailDelivery | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const recipientList = recipientsRaw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  function toggleAttachment(id: string) {
    setAttachmentIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function handleConnectGmail() {
    setBusy(true);
    setError(null);
    try {
      const { authorize_url } = await api.getGmailConnectUrl();
      window.location.href = authorize_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start Gmail OAuth.");
      setBusy(false);
    }
  }

  async function handleDisconnectGmail() {
    setBusy(true);
    setError(null);
    try {
      await api.disconnectGmail();
      const refreshed = await api.getGmailStatus();
      onGmailStatusChanged(refreshed);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to disconnect Gmail.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePrepareDraft() {
    if (recipientList.length === 0) {
      setError("Enter at least one recipient email address.");
      return;
    }
    if (!subject.trim() || !body.trim()) {
      setError("Subject and message body are required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const draft = await api.createEmailDraft(projectId, {
        recipients: recipientList,
        subject: subject.trim(),
        body: body.trim(),
        attachment_ids: attachmentIds,
      });
      setActiveDraft(draft);
      onDeliveryChanged(draft);
      setConfirmOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to prepare email draft.");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmSend() {
    if (!activeDraft) return;
    setBusy(true);
    setError(null);
    try {
      const sent = await api.confirmAndSendEmail(activeDraft.id, {
        confirm_send: true,
        recipients: activeDraft.recipients,
        subject: activeDraft.subject,
        body: activeDraft.body,
        attachment_ids: activeDraft.attachment_ids,
      });
      setActiveDraft(sent);
      onDeliveryChanged(sent);
      setConfirmOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Email send failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReconcile(deliveryId: string, resolution: "sent" | "failed") {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.reconcileEmail(deliveryId, { resolution });
      onDeliveryChanged(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reconcile delivery status.");
    } finally {
      setBusy(false);
    }
  }

  const attachedFiles = exportsList.filter((e) =>
    (activeDraft?.attachment_ids ?? attachmentIds).includes(e.id)
  );

  return (
    <section className="surface-card p-5 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-[#E4E7EC] pb-4">
        <div className="flex items-start gap-2.5">
          <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#315EFB]/10 text-[#315EFB]">
            <Mail className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-[#17202A]">Email review &amp; Gmail dispatch</h2>
            <p className="text-xs text-[#667085] mt-0.5">
              Drafting never sends email. Sending requires connecting Gmail and confirming recipients,
              message, and attachments.
            </p>
          </div>
        </div>

        {gmailStatus && (
          <div className="flex flex-wrap items-center gap-2">
            {!gmailStatus.configured ? (
              <span className="rounded-full bg-[#B7791F]/10 border border-[#B7791F]/30 px-3 py-1 text-xs font-medium text-[#B7791F]">
                Google OAuth credentials missing
              </span>
            ) : gmailStatus.connected ? (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#16845B]/10 border border-[#16845B]/30 px-3 py-1 text-xs font-medium text-[#16845B]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Connected: {gmailStatus.connected_email}</span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleDisconnectGmail()}
                  className="inline-flex items-center gap-1 rounded-[8px] border border-[#E4E7EC] px-3 py-1.5 text-xs font-medium text-[#667085] hover:text-[#C0392B]"
                >
                  <Unplug className="h-3.5 w-3.5" />
                  <span>Disconnect</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleConnectGmail()}
                className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-3.5 py-1.5 text-xs font-medium text-white"
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Connect Gmail</span>
              </button>
            )}
          </div>
        )}
      </div>

      {gmailStatus && !gmailStatus.configured && (
        <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs text-[#667085] space-y-1">
          <p className="font-medium text-[#17202A]">Google Cloud OAuth setup required:</p>
          <p>
            Add <code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code> to{" "}
            <code>backend/.env</code> with authorized redirect URI{" "}
            <code>{gmailStatus.redirect_uri}</code>, then restart the backend API.
          </p>
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-[8px] border border-[#C0392B]/30 bg-[#C0392B]/10 px-3 py-2 text-xs text-[#C0392B]"
        >
          {error}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-3">
          <div>
            <label
              htmlFor="email-recipients"
              className="block text-xs font-medium text-[#17202A] mb-1"
            >
              Recipients <span className="text-[#667085]">(comma-separated)</span>
            </label>
            <input
              id="email-recipients"
              type="text"
              value={recipientsRaw}
              onChange={(e) => setRecipientsRaw(e.target.value)}
              placeholder="lead@company.com, ops@company.com"
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
            />
            {recipientList.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-2">
                {recipientList.map((r, i) => (
                  <span
                    key={`${r}-${i}`}
                    className="rounded-full border border-[#E4E7EC] bg-[#F7F8FA] px-2.5 py-0.5 text-[11px] font-medium text-[#17202A]"
                  >
                    {r}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div>
            <label htmlFor="email-subject" className="block text-xs font-medium text-[#17202A] mb-1">
              Subject
            </label>
            <input
              id="email-subject"
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
            />
          </div>

          <div>
            <label htmlFor="email-body" className="block text-xs font-medium text-[#17202A] mb-1">
              Message body
            </label>
            <textarea
              id="email-body"
              rows={5}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="w-full rounded-[8px] border border-[#E4E7EC] px-3 py-2 text-xs bg-white"
            />
          </div>
        </div>

        <div className="space-y-3">
          <p className="inline-flex items-center gap-1.5 text-xs font-medium text-[#17202A]">
            <Paperclip className="h-3.5 w-3.5 text-[#667085]" />
            <span>Attachments from generated exports</span>
          </p>
          {exportsList.length === 0 ? (
            <p className="text-xs text-[#667085] rounded-[8px] border border-dashed border-[#E4E7EC] p-4">
              No .xlsx workbooks or .pdf reports generated yet. Generate exports above to attach
              them here.
            </p>
          ) : (
            <div className="space-y-1.5 max-h-48 overflow-y-auto border border-[#E4E7EC] rounded-[8px] p-3">
              {exportsList.map((exp) => (
                <label key={exp.id} className="flex items-center gap-2 text-xs text-[#17202A]">
                  <input
                    type="checkbox"
                    checked={attachmentIds.includes(exp.id)}
                    onChange={() => toggleAttachment(exp.id)}
                  />
                  <span className="truncate flex-1">{exp.filename}</span>
                  <span className="rounded bg-[#F7F8FA] border border-[#E4E7EC] px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[#667085]">
                    {exp.output_type}
                  </span>
                </label>
              ))}
            </div>
          )}

          <div className="pt-2">
            <button
              type="button"
              disabled={busy || !gmailStatus?.connected}
              onClick={() => void handlePrepareDraft()}
              className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>
                {gmailStatus?.connected
                  ? "Review & confirm send..."
                  : "Connect Gmail above to send"}
              </span>
            </button>
          </div>
        </div>
      </div>

      {deliveries.length > 0 && (
        <div className="border-t border-[#E4E7EC] pt-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[#667085]">
            Email delivery history
          </h3>
          <ul className="divide-y divide-[#E4E7EC] text-xs">
            {deliveries.map((d) => (
              <li
                key={d.id}
                className="py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
              >
                <div>
                  <p className="font-medium text-[#17202A]">
                    {d.subject} → {d.recipients.join(", ")}
                  </p>
                  <p className="text-[#667085] tabular-nums">
                    Status: <strong className="uppercase">{d.status}</strong> • Updated{" "}
                    {formatUtcToLocal(d.updated_at)}
                    {d.provider_message_id ? ` • ID: ${d.provider_message_id}` : ""}
                  </p>
                  {d.error_message && <p className="text-[#C0392B]">{d.error_message}</p>}
                </div>

                {d.status === "unknown" && (
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleReconcile(d.id, "sent")}
                      className="rounded border border-[#16845B] text-[#16845B] px-2 py-1 text-[11px] font-medium"
                    >
                      Mark sent
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleReconcile(d.id, "failed")}
                      className="rounded border border-[#C0392B] text-[#C0392B] px-2 py-1 text-[11px] font-medium"
                    >
                      Mark failed
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {confirmOpen && activeDraft && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#17202A]/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-send-title"
        >
          <div className="w-full max-w-lg surface-card p-6 space-y-4">
            <h3 id="confirm-send-title" className="text-lg font-semibold text-[#17202A]">
              Confirm email send
            </h3>
            <div className="rounded-[8px] bg-[#F7F8FA] border border-[#E4E7EC] p-3 text-xs space-y-1.5">
              <p>
                <strong>From:</strong> {gmailStatus?.connected_email}
              </p>
              <p>
                <strong>To:</strong> {activeDraft.recipients.join(", ")}
              </p>
              <p>
                <strong>Subject:</strong> {activeDraft.subject}
              </p>
              <p>
                <strong>Attachments:</strong>{" "}
                {attachedFiles.length > 0
                  ? attachedFiles.map((f) => f.filename).join(", ")
                  : "None"}
              </p>
              <div className="pt-2 border-t border-[#E4E7EC] whitespace-pre-wrap text-[#17202A]">
                {activeDraft.body}
              </div>
            </div>

            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                disabled={busy}
                onClick={() => setConfirmOpen(false)}
                className="rounded-[8px] border border-[#E4E7EC] px-4 py-2 text-xs font-medium text-[#17202A]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleConfirmSend()}
                className="inline-flex items-center gap-1.5 rounded-[8px] bg-[#315EFB] hover:bg-[#244DE0] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                <span>{busy ? "Sending..." : "Send email now"}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
