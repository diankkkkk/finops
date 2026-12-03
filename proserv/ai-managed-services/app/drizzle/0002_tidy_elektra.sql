CREATE TABLE "app"."reports" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"kind" text DEFAULT 'comparison' NOT NULL,
	"title" text NOT NULL,
	"focus_client" text NOT NULL,
	"bench_name" text NOT NULL,
	"payload" jsonb NOT NULL,
	"created_by" text NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"last_shared_at" timestamp with time zone,
	"shared_to" text
);
--> statement-breakpoint
CREATE INDEX "reports_created_idx" ON "app"."reports" USING btree ("created_at");