CREATE SCHEMA IF NOT EXISTS "app";
--> statement-breakpoint
CREATE TABLE "app"."client_scorecard" (
	"client_name" text PRIMARY KEY NOT NULL,
	"tier" integer NOT NULL,
	"region" text NOT NULL,
	"is_affected" boolean DEFAULT false NOT NULL,
	"sla_attainment_pct" double precision,
	"open_backlog" integer,
	"fcr_pct" double precision,
	"avg_csat" double precision,
	"cost_to_serve_usd" double precision,
	"handoffs_per_incident" double precision,
	"credits_exposed_usd" double precision,
	"health_status" text NOT NULL,
	"breach_window_days" integer
);
--> statement-breakpoint
CREATE TABLE "app"."conversations" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"user_email" text NOT NULL,
	"title" text NOT NULL,
	"kind" text DEFAULT 'default' NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."escalations" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"finding_id" text NOT NULL,
	"client_name" text NOT NULL,
	"priority" text NOT NULL,
	"sla_count" integer DEFAULT 0 NOT NULL,
	"breach_window_days" integer,
	"body" text NOT NULL,
	"raised_by" text NOT NULL,
	"status" text DEFAULT 'raised' NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."feedback" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"message_id" uuid NOT NULL,
	"user_email" text NOT NULL,
	"value" text NOT NULL,
	"rationale" text,
	"trace_id" text,
	"mlflow_assessment_id" text,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."findings" (
	"finding_id" text PRIMARY KEY NOT NULL,
	"title" text NOT NULL,
	"severity" text NOT NULL,
	"status" text DEFAULT 'open' NOT NULL,
	"domain" text NOT NULL,
	"clients_affected" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"summary" text NOT NULL,
	"credits_exposed_usd" double precision DEFAULT 0 NOT NULL,
	"handoffs_per_incident" double precision,
	"cohort_norm" double precision,
	"fcr_delta" double precision,
	"breach_window_days" integer,
	"escalating_weeks" integer DEFAULT 0 NOT NULL,
	"expected_impact" text,
	"briefing_ready" boolean DEFAULT false NOT NULL,
	"decision_log" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."messages" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"conversation_id" uuid NOT NULL,
	"role" text NOT NULL,
	"content" text NOT NULL,
	"position" integer NOT NULL,
	"trace_id" text,
	"thinking" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"error" text,
	"canceled" boolean DEFAULT false NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."remediation_paths" (
	"path_id" text PRIMARY KEY NOT NULL,
	"finding_id" text NOT NULL,
	"title" text NOT NULL,
	"recommendation" text NOT NULL,
	"confidence" double precision DEFAULT 0 NOT NULL,
	"expected_impact" text,
	"effort" text,
	"addresses_root_cause" text,
	"msa_constraint" text
);
--> statement-breakpoint
CREATE TABLE "app"."remediation_tasks" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"finding_id" text NOT NULL,
	"path_id" text,
	"title" text NOT NULL,
	"owner" text NOT NULL,
	"effort" text,
	"status" text DEFAULT 'created' NOT NULL,
	"created_by" text NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
ALTER TABLE "app"."escalations" ADD CONSTRAINT "escalations_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."feedback" ADD CONSTRAINT "feedback_message_id_messages_id_fk" FOREIGN KEY ("message_id") REFERENCES "app"."messages"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."messages" ADD CONSTRAINT "messages_conversation_id_conversations_id_fk" FOREIGN KEY ("conversation_id") REFERENCES "app"."conversations"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."remediation_paths" ADD CONSTRAINT "remediation_paths_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."remediation_tasks" ADD CONSTRAINT "remediation_tasks_finding_id_findings_finding_id_fk" FOREIGN KEY ("finding_id") REFERENCES "app"."findings"("finding_id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "conversations_user_idx" ON "app"."conversations" USING btree ("user_email","updated_at");--> statement-breakpoint
CREATE INDEX "conversations_kind_idx" ON "app"."conversations" USING btree ("user_email","kind");--> statement-breakpoint
CREATE INDEX "escalations_finding_idx" ON "app"."escalations" USING btree ("finding_id");--> statement-breakpoint
CREATE INDEX "feedback_message_idx" ON "app"."feedback" USING btree ("message_id");--> statement-breakpoint
CREATE INDEX "findings_status_idx" ON "app"."findings" USING btree ("status","severity");--> statement-breakpoint
CREATE UNIQUE INDEX "messages_convo_pos_uq" ON "app"."messages" USING btree ("conversation_id","position");--> statement-breakpoint
CREATE INDEX "remediation_paths_finding_idx" ON "app"."remediation_paths" USING btree ("finding_id");--> statement-breakpoint
CREATE INDEX "remediation_tasks_finding_idx" ON "app"."remediation_tasks" USING btree ("finding_id");