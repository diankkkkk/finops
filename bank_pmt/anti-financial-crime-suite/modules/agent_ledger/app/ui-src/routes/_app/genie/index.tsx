import { createFileRoute } from "@tanstack/react-router";
import { GenieChatPanel } from "@/components/genie-chat-panel";

export const Route = createFileRoute("/_app/genie/")({
  component: GeniePage,
});

function GeniePage() {
  return (
    <div className="flex flex-col gap-8 max-w-[1100px]">
      <header>
        <div className="eyebrow mb-3">INVESTIGATE WITH GENIE</div>
        <h1 className="display-headline mb-3">
          Ask the ledger <em>anything.</em>
        </h1>
        <p className="text-[15px] leading-[1.6] text-muted-foreground max-w-[680px]">
          Natural-language audit queries over decision and trace data. Genie
          writes the SQL, runs it on your governed schema, and shows its work —
          every answer is a query you can copy, share, or pin to a dashboard.
        </p>
      </header>

      <div className="rounded-xl border bg-card overflow-hidden flex flex-col h-[680px]">
        <GenieChatPanel embedded />
      </div>

      <p className="text-[12.5px] text-muted-foreground max-w-[700px]">
        Genie queries are governed by Unity Catalog. Every question is logged
        with the SQL it produced and the rows it returned, so audit can replay
        any conversation.
      </p>
    </div>
  );
}
