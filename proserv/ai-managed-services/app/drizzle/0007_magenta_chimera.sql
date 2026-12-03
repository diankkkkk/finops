CREATE TABLE "app"."finding_events" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"scan_ts" timestamp with time zone NOT NULL,
	"finding_key" text NOT NULL,
	"finding_id" text NOT NULL,
	"event" text NOT NULL,
	"reason" text,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "app"."findings" ADD COLUMN IF NOT EXISTS "finding_key" text;--> statement-breakpoint
ALTER TABLE "app"."findings" ADD COLUMN IF NOT EXISTS "last_seen_at" timestamp with time zone;--> statement-breakpoint
CREATE UNIQUE INDEX "finding_events_scan_key_uidx" ON "app"."finding_events" USING btree ("scan_ts","finding_key");--> statement-breakpoint
CREATE INDEX "finding_events_finding_idx" ON "app"."finding_events" USING btree ("finding_id");--> statement-breakpoint
CREATE UNIQUE INDEX "findings_key_uidx" ON "app"."findings" USING btree ("finding_key");