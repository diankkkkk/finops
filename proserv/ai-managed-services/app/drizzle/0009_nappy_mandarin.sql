CREATE TABLE "app"."customer_briefings" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"finding_id" text NOT NULL,
	"client_name" text NOT NULL,
	"body" text NOT NULL,
	"status" text DEFAULT 'ready' NOT NULL,
	"approved_by" text NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "app"."customer_briefings" ADD CONSTRAINT "customer_briefings_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "customer_briefings_uidx" ON "app"."customer_briefings" USING btree ("finding_id","client_name");