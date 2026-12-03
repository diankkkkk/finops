ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "practice" text;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "sla_target_pct" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "fcr_target_pct" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "dwell_target_hours" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "margin_target_pct" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "arr_usd" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "renewal_in_days" integer;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "msa_id" text;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "change_window_rule" text;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "named_resource_clause" boolean;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "manager_name" text;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "manager_email" text;