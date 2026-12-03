CREATE TABLE "app"."client_action_drafts" (
	"finding_id" text NOT NULL,
	"client_name" text NOT NULL,
	"kind" text NOT NULL,
	"conversation_id" uuid NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "app"."client_action_drafts" ADD CONSTRAINT "client_action_drafts_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."client_action_drafts" ADD CONSTRAINT "client_action_drafts_conversation_id_conversations_id_fk" FOREIGN KEY ("conversation_id") REFERENCES "app"."conversations"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "client_action_drafts_uidx" ON "app"."client_action_drafts" USING btree ("finding_id","client_name","kind");