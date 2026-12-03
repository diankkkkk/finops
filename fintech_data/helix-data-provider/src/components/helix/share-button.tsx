"use client";

import { useEffect, useState } from "react";
import {
  CalendarClock,
  Check,
  Loader2,
  ShieldCheck,
  Share2,
  X,
} from "lucide-react";
import { SqlBlock } from "@/components/helix/sql-block";

const SHARE_TTL_DAYS = 30;

function formatExpiry(days: number): { date: string; daysLeft: number } {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const date = d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  return { date, daysLeft: days };
}

type Phase = "confirm" | "provisioning" | "ready";

const PROV_STEPS = [
  "Validating request and entitlement",
  "Creating Delta Share recipient",
  "Adding tables to share",
  "Granting SELECT permission",
  "Mounting helix_share catalog in your workspace",
] as const;

/**
 * Delta Sharing flow modal — controlled.
 *
 * Phases:
 *   confirm      → user reviews + submits the request
 *   provisioning → animated multi-step stepper (creates recipient, share,
 *                  grants, mounts). Each step completes sequentially.
 *   ready        → success state with recipient-side query, mount info, TTL.
 *
 * Today the provisioning is simulated. In production each step would map to
 * a real UC Sharing API call (create_recipient, create_share, add_object,
 * grant, create_catalog).
 */
export function ShareModal({
  open,
  onClose,
  table,
  productName,
}: {
  open: boolean;
  onClose: () => void;
  table: string;
  productName: string;
}) {
  const [phase, setPhase] = useState<Phase>("confirm");
  const [stepIdx, setStepIdx] = useState(0);

  // Reset when reopened.
  useEffect(() => {
    if (open) {
      setPhase("confirm");
      setStepIdx(0);
    }
  }, [open]);

  // Drive the stepper while in provisioning.
  useEffect(() => {
    if (phase !== "provisioning") return;
    if (stepIdx >= PROV_STEPS.length) {
      const t = setTimeout(() => setPhase("ready"), 400);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => setStepIdx((s) => s + 1), 650);
    return () => clearTimeout(t);
  }, [phase, stepIdx]);

  const RECIPIENT_CATALOG = "helix_share";
  const [, ...rest] = table.split(".");
  const recipientPath = [RECIPIENT_CATALOG, ...rest].join(".");

  const querySql = `-- ${productName}: available in your workspace via Delta Sharing.
-- Run from any notebook or SQL warehouse in YOUR workspace:
SELECT * FROM ${recipientPath}
LIMIT 100;`;

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-6"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-md shadow-xl max-w-2xl w-full max-h-[90vh] overflow-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between sticky top-0 bg-white">
          <div className="flex items-center gap-2">
            <PhaseIcon phase={phase} />
            <div>
              <h3 className="text-[14px] font-semibold text-slate-900">
                {phase === "confirm"
                  ? `Request access · ${productName}`
                  : phase === "provisioning"
                    ? `Provisioning ${productName}…`
                    : `${productName} is now available in your workspace`}
              </h3>
              <p className="text-[11.5px] text-slate-500">
                {phase === "confirm"
                  ? "Review the share details below and submit"
                  : phase === "provisioning"
                    ? "Creating recipient and granting access"
                    : "Granted via Delta Sharing · just now"}
              </p>
            </div>
          </div>
          <button
            aria-label="Close"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        {phase === "confirm" && (
          <ConfirmStep
            table={table}
            recipientPath={recipientPath}
            onSubmit={() => setPhase("provisioning")}
            onCancel={onClose}
          />
        )}

        {phase === "provisioning" && <ProvisioningStep stepIdx={stepIdx} />}

        {phase === "ready" && (
          <ReadyStep
            table={table}
            recipientPath={recipientPath}
            querySql={querySql}
          />
        )}

        <footer className="px-5 py-3 border-t border-slate-200 flex justify-end gap-2 sticky bottom-0 bg-white">
          <button
            onClick={onClose}
            className="h-8 px-3 text-[13px] rounded border border-slate-300 hover:bg-slate-50 text-slate-700"
          >
            {phase === "ready" ? "Close" : "Cancel"}
          </button>
          {phase === "confirm" && (
            <button
              onClick={() => setPhase("provisioning")}
              className="h-8 px-3 inline-flex items-center text-[13px] rounded text-white"
              style={{ background: "var(--brand-topbar)" }}
            >
              Submit request
            </button>
          )}
          {phase === "ready" && (
            <a
              href={`${process.env.NEXT_PUBLIC_DATABRICKS_HOST ?? ""}/explore/data/${table.replace(/\./g, "/")}`}
              target="_blank"
              rel="noopener noreferrer"
              className="h-8 px-3 inline-flex items-center text-[13px] rounded text-white"
              style={{ background: "var(--brand-topbar)" }}
            >
              Open in Catalog Explorer
            </a>
          )}
        </footer>
      </div>
    </div>
  );
}

function PhaseIcon({ phase }: { phase: Phase }) {
  if (phase === "confirm") {
    return (
      <div className="h-7 w-7 rounded-full inline-flex items-center justify-center bg-blue-50 text-[color:var(--brand-topbar)]">
        <Share2 className="h-4 w-4" />
      </div>
    );
  }
  if (phase === "provisioning") {
    return (
      <div className="h-7 w-7 rounded-full inline-flex items-center justify-center bg-slate-100 text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" />
      </div>
    );
  }
  return (
    <div className="h-7 w-7 rounded-full inline-flex items-center justify-center bg-emerald-50 text-emerald-700">
      <Check className="h-4 w-4" />
    </div>
  );
}

function ConfirmStep({
  table,
  recipientPath,
  onSubmit,
  onCancel,
}: {
  table: string;
  recipientPath: string;
  onSubmit: () => void;
  onCancel: () => void;
}) {
  void onSubmit;
  void onCancel;
  const exp = formatExpiry(SHARE_TTL_DAYS);
  return (
    <div className="px-5 py-5 space-y-4">
      <p className="text-[13px] text-slate-700">
        Submitting will create a Delta Share recipient for your workspace, add
        the table to the share, and grant <span className="font-mono">SELECT</span>{" "}
        access. The share auto-revokes on <strong>{exp.date}</strong>.
      </p>

      <div className="grid grid-cols-2 gap-3 text-[12.5px]">
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Source table (provider)
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-900 break-all">
            {table}
          </div>
        </div>
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Available as (recipient)
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-900 break-all">
            {recipientPath}
          </div>
        </div>
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Permission
          </div>
          <div className="mt-1 text-slate-900">SELECT only</div>
        </div>
        <div className="border border-amber-200 bg-amber-50/50 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-amber-700 flex items-center gap-1">
            <CalendarClock className="h-3 w-3" /> Auto-revoke
          </div>
          <div className="mt-1 text-slate-900 font-medium">{exp.date}</div>
          <div className="text-[10.5px] text-slate-500">
            {exp.daysLeft} days from grant
          </div>
        </div>
      </div>

      <div className="rounded border border-blue-100 bg-blue-50/40 p-3 text-[12px] text-slate-700 flex items-start gap-2">
        <ShieldCheck className="h-4 w-4 text-[color:var(--brand-topbar)] shrink-0 mt-0.5" />
        <span>
          Your request is governed by the entitlement attached to this product.
          The provider can revoke access at any time. Audit log records this
          request and every subsequent query.
        </span>
      </div>
    </div>
  );
}

function ProvisioningStep({ stepIdx }: { stepIdx: number }) {
  return (
    <div className="px-5 py-5">
      <ul className="space-y-2.5">
        {PROV_STEPS.map((label, i) => {
          const done = i < stepIdx;
          const active = i === stepIdx;
          return (
            <li
              key={label}
              className={`flex items-center gap-3 text-[13px] ${
                done
                  ? "text-emerald-700"
                  : active
                    ? "text-slate-900"
                    : "text-slate-400"
              }`}
            >
              <span
                className={`h-5 w-5 rounded-full inline-flex items-center justify-center shrink-0 ${
                  done
                    ? "bg-emerald-50 text-emerald-700"
                    : active
                      ? "bg-blue-50 text-[color:var(--brand-topbar)]"
                      : "bg-slate-100 text-slate-400"
                }`}
              >
                {done ? (
                  <Check className="h-3 w-3" />
                ) : active ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
                )}
              </span>
              {label}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ReadyStep({
  table,
  recipientPath,
  querySql,
}: {
  table: string;
  recipientPath: string;
  querySql: string;
}) {
  const exp = formatExpiry(SHARE_TTL_DAYS);
  return (
    <div className="px-5 py-5">
      <p className="text-[13px] text-slate-700 mb-3">
        The dataset is now a Unity Catalog table in your workspace. Query it
        from any notebook, SQL editor, or AI/BI dashboard.
      </p>
      <SqlBlock title="Quick start" sql={querySql} runnable={false} />

      <div className="mt-4 grid grid-cols-2 lg:grid-cols-4 gap-3 text-[12.5px]">
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Source table
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-900 break-all">
            {table}
          </div>
        </div>
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Available as
          </div>
          <div className="mt-1 font-mono text-[11px] text-slate-900 break-all">
            {recipientPath}
          </div>
        </div>
        <div className="border border-slate-200 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            Permission
          </div>
          <div className="mt-1 text-slate-900">SELECT</div>
        </div>
        <div className="border border-amber-200 bg-amber-50/50 rounded p-3">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-amber-700 flex items-center gap-1">
            <CalendarClock className="h-3 w-3" />
            Expires
          </div>
          <div className="mt-1 text-slate-900 font-medium">{exp.date}</div>
          <div className="text-[10.5px] text-slate-500">
            {exp.daysLeft} days · auto-revoke
          </div>
        </div>
      </div>
      <p className="mt-3 text-[11.5px] text-slate-400 italic">
        Demo: in production this triggers a real Delta Sharing flow with a
        30-day TTL on the recipient credential.
      </p>
    </div>
  );
}
