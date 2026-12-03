// The approvers' budgets panel (issue #82 and #83): every person's spend and ceiling today, and the pending requests, rendered
// by the kit's AdminBudgets. Opened from the identity menu, for approvers only. The approval reason is typed here, once, and
// recorded with the decision.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { AdminBudgets } from "@/components/shell";
import { ApiError } from "@/lib/api";
import { approveBudgetRequest, getBudgetAdmin } from "@/lib/budget";

export const APPROVAL_REASON_MIN = 3;
export const SECOND_APPROVER_NOTE = "You asked for this raise, so a second approver approves it.";
export const APPROVAL_FAILED_NOTE = "The approval was not recorded. Try again.";

/** Four-eyes: the server refuses an approver's own raise (403 self-approval-disallowed). Anything else is a retry. */
export function approvalErrorNote(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    const body = error.body as { error?: unknown } | null;
    if (body?.error === "self-approval-disallowed") return SECOND_APPROVER_NOTE;
  }
  return APPROVAL_FAILED_NOTE;
}

export function BudgetAdminPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const admin = useQuery({
    queryKey: ["/api/budget/admin"],
    queryFn: getBudgetAdmin,
    enabled: open,
    refetchInterval: open ? 15_000 : false,
  });
  const approve = useMutation({
    mutationFn: (id: string) => approveBudgetRequest(id, reason.trim()),
    onSuccess: (r) => {
      setNote(`Approved ${r.tokens.toLocaleString("en-US")} tokens for ${r.principal}.`);
      void queryClient.invalidateQueries({ queryKey: ["/api/budget/admin"] });
      void queryClient.invalidateQueries({ queryKey: ["/api/budget"] });
    },
    onError: (e) => setNote(approvalErrorNote(e)),
  });
  if (!open) return null;
  const requests = admin.data?.requests ?? [];
  const pending = requests.some((r) => r.status === "pending");
  const onApprove = (id: string) => {
    if (reason.trim().length < APPROVAL_REASON_MIN) {
      setNote(`Add a reason first, at least ${APPROVAL_REASON_MIN} characters.`);
      return;
    }
    approve.mutate(id);
  };
  // The panel is a modal like the kit's ConfirmDialog (centred, over the page, scrolls inside itself), so the header and
  // the Run now button stay where they are. The reason belongs to an approval, so it shows only with a pending request.
  return (
    <div className="dc-overlay" role="presentation" onClick={onClose}>
      <div className="dc-dialog ffd-budget-admin" role="dialog" aria-modal="true" aria-label="Budgets (admin view)"
           data-testid="budget-admin" onClick={(e) => e.stopPropagation()}>
        <div className="ffd-budget-admin-head">
          <button type="button" onClick={onClose}>Close</button>
        </div>
        {pending ? (
          <label className="ffd-quiet">
            Reason for the approval
            <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} aria-label="Reason for the approval" />
          </label>
        ) : null}
        <AdminBudgets
          rows={admin.data?.rows ?? null}
          requests={requests.map((r) => ({
            id: r.request_id, principal: r.principal, requested_tokens: r.tokens, reason: r.reason,
            status: r.status, requested_at: r.requested_at,
          }))}
          busy={approve.isPending}
          note={approve.isPending ? "Recording the budget change." : note}
          error={admin.isError ? "Could not load the budgets." : null}
          onApprove={onApprove}
        />
      </div>
    </div>
  );
}
