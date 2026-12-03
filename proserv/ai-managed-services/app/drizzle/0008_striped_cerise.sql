CREATE TABLE "app"."conversation_findings" (
	"conversation_id" uuid NOT NULL,
	"finding_id" text NOT NULL,
	"linked_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "app"."conversation_findings" ADD CONSTRAINT "conversation_findings_conversation_id_conversations_id_fk" FOREIGN KEY ("conversation_id") REFERENCES "app"."conversations"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."conversation_findings" ADD CONSTRAINT "conversation_findings_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "conversation_findings_uidx" ON "app"."conversation_findings" USING btree ("conversation_id","finding_id");--> statement-breakpoint
CREATE INDEX "conversation_findings_finding_idx" ON "app"."conversation_findings" USING btree ("finding_id");