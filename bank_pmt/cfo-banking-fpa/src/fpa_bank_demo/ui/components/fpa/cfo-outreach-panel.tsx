import * as Dialog from "@radix-ui/react-dialog";
import { Copy, MessageSquare, Sparkles } from "lucide-react";
import { useCallback, useState } from "react";
import { toast } from "sonner";
import { usePersona } from "@/lib/persona-context";
import { PERSONA_BY_ID } from "@/lib/persona-types";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type TeamRow = {
  stageId: keyof typeof PERSONA_BY_ID;
  slackChannel: string;
  focus: string;
};

const TEAM_ROWS: TeamRow[] = [
  {
    stageId: "macro",
    slackChannel: "#macro-fpa",
    focus: "Fed path, inflation, deposit beta narrative",
  },
  {
    stageId: "balance",
    slackChannel: "#alm-balance-sheet",
    focus: "Portfolio mix, duration, lending balances",
  },
  {
    stageId: "treasury",
    slackChannel: "#treasury-ftp",
    focus: "FTP curve, liquidity charges, wholesale funding",
  },
  {
    stageId: "loss",
    slackChannel: "#credit-risk-cecl",
    focus: "CECL, vintage curves, provision overlays",
  },
  {
    stageId: "fpa",
    slackChannel: "#group-fpa-close",
    focus: "Cross-footing, bridge to board pack",
  },
];

function buildDraft(params: {
  leadName: string;
  teamFocus: string;
  cfoName: string;
}): string {
  return [
    `Hi ${params.leadName.split(" ")[0]},`,
    "",
    `Following up on ${params.teamFocus} ahead of the forecast close. Can you walk me through the top two drivers you're holding this cycle and any elasticity tests we should stress in committee?`,
    "",
    `Thanks,`,
    params.cfoName.split("—")[0]?.trim() ?? params.cfoName,
  ].join("\n");
}

export function CfoOutreachPanel() {
  const { persona, completedStages } = usePersona();
  const [openId, setOpenId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const cfo = PERSONA_BY_ID.cfo;

  const openDraft = useCallback(
    (row: TeamRow) => {
      const p = PERSONA_BY_ID[row.stageId];
      const text = buildDraft({
        leadName: p.displayName,
        teamFocus: row.focus,
        cfoName: cfo.displayName,
      });
      setDraft(text);
      setOpenId(row.stageId);
    },
    [cfo.displayName],
  );

  const copyDraft = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(draft);
      toast.success("Copied to clipboard — paste into Slack or email.");
    } catch {
      toast.error("Clipboard unavailable in this browser context.");
    }
  }, [draft]);

  if (persona.id !== "cfo") return null;

  return (
    <div
      className={cn(
        "rounded-xl border border-brass/35 bg-gradient-to-br from-brass/10 via-background to-background p-4 shadow-md",
        "ring-1 ring-brass/15",
      )}
    >
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brass/20 text-brass-mid">
          <MessageSquare className="h-5 w-5" />
        </div>
        <div className="min-w-0 space-y-1">
          <h3 className="font-display text-sm font-semibold text-foreground">CFO — team follow-ups</h3>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Review each lane’s assumptions in the list, then reach out with a pre-written note. In production,
            wire this to Slack Connect or your ticketing system; here you can copy into{" "}
            <span className="text-foreground/90">Slack</span> alongside the workspace.
          </p>
        </div>
      </div>

      <ul className="mt-4 space-y-2">
        {TEAM_ROWS.map((row) => {
          const p = PERSONA_BY_ID[row.stageId];
          const signed = completedStages.includes(row.stageId);
          return (
            <li
              key={row.stageId}
              className="flex flex-col gap-2 rounded-lg border border-border/60 bg-card/40 px-3 py-2.5 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 space-y-0.5">
                <p className="text-sm font-medium leading-tight">
                  {p.label}{" "}
                  <span className="text-muted-foreground font-normal">— {p.displayName}</span>
                </p>
                <p className="text-[11px] text-muted-foreground">{row.focus}</p>
                <p className="text-[10px] text-muted-foreground">
                  Slack: <code className="rounded bg-muted px-1">{row.slackChannel}</code>
                  {signed ? (
                    <span className="text-emerald-700 dark:text-emerald-400/90"> · Stage signed off</span>
                  ) : (
                    <span className="text-amber-700 dark:text-amber-400/80"> · Pending sign-off</span>
                  )}
                </p>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="shrink-0 gap-1.5"
                onClick={() => openDraft(row)}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Draft follow-up
              </Button>
            </li>
          );
        })}
      </ul>

      <p className="mt-3 text-[10px] text-muted-foreground leading-relaxed border-t border-border/50 pt-3">
        <strong className="text-foreground/80">Databricks:</strong> Pair this app with a SQL editor tab — drivers in your
        demo catalog (e.g. <code className="rounded bg-muted px-1 text-[10px]">fpa_demo</code>) can be queried next to the UI for
        traceability in committee prep.
      </p>

      <Dialog.Root
        open={openId !== null}
        onOpenChange={(o) => {
          if (!o) setOpenId(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 data-[state=open]:animate-in fade-in-0" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-lg max-h-[85vh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-background p-5 shadow-lg duration-200 data-[state=open]:animate-in fade-in-0 zoom-in-95">
            <Dialog.Title className="font-display text-base font-semibold">Follow-up message</Dialog.Title>
            <Dialog.Description className="mt-1 text-xs text-muted-foreground">
              Edit and paste into Slack or email — nothing is sent from this demo.
            </Dialog.Description>
            <Textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={10}
              className="mt-4 font-mono text-[13px] leading-relaxed"
            />
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setOpenId(null)}>
                Close
              </Button>
              <Button type="button" className="gap-2" onClick={copyDraft}>
                <Copy className="h-4 w-4" />
                Copy text
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
