import { useQuery, useSuspenseQuery, useMutation } from "@tanstack/react-query";
import type { UseQueryOptions, UseSuspenseQueryOptions, UseMutationOptions } from "@tanstack/react-query";
export class ApiError extends Error {
    status: number;
    statusText: string;
    body: unknown;
    constructor(status: number, statusText: string, body: unknown){
        super(`HTTP ${status}: ${statusText}`);
        this.name = "ApiError";
        this.status = status;
        this.statusText = statusText;
        this.body = body;
    }
}
export type AgentAttemptOut = {
    git_sha?: string | null;
    principal?: string | null;
    recorded_at?: string | null;
    refusals?: Refusal[];
    run_id: number;
    state: "queued" | "running" | "done" | "failed";
    trigger?: "app" | "gate" | null;
    unchanged?: boolean | null;
} & {
};
export type AgentRunOut = {
    run_id: number;
    started_at: string;
    state: "queued" | "running" | "pending_approval" | "no_change" | "failed";
} & {
};
export type AgentStep = {
    key: string;
    label: string;
    source?: string | null;
    status: "done" | "running" | "waiting" | "halted" | "skipped";
    time?: string | null;
} & {
};
export type AgentStepsOut = {
    halt_reason: string | null;
    halted: boolean;
    outcome: string | null;
    proposal_id: string | null;
    run_id: number;
    source: "portfolio_agent run output" | "portfolio_agent run state" | "mock fixture";
    state: "queued" | "running" | "pending_approval" | "no_change" | "failed";
    steps: AgentStep[];
} & {
};
export type Approval = {
    approval_id: string;
    approved_at: string;
    approved_by: string;
    proposal_hash: string;
    proposal_id: string;
} & {
};
export type ApproveIn = {
    proposal_hash: string;
} & {
};
export type ApproveOut = {
    approval: Approval;
    proposal: ProposalOut;
    routing_version: string;
} & {
};
export type AssetLink = {
    kind: "genie" | "serving_endpoint" | "catalog" | "warehouse" | "lakebase" | "job";
    label: string;
    url: string;
} & {
};
export type AssetsOut = {
    catalog?: string | null;
    genie_space_id?: string | null;
    job_ids?: Record<string, number>;
    lakebase_project_id?: string | null;
    links?: AssetLink[];
    scoring_endpoint?: string | null;
    workspace_host?: string | null;
} & {
};
export type AuditRecordRow = {
    approver_email: string;
    executed_at: string;
    proposal_id: string;
    segment_code: string;
    version_number: string;
} & {
};
export type AuditorVerifyOut = {
    auditors_group: string;
    data_mode: "mock" | "live";
    principal: string;
    record: AuditRecordRow[];
    write_attempt: AuditorWriteAttempt;
} & {
};
export type AuditorWriteAttempt = {
    attempt: string;
    error_class?: string | null;
    message?: string | null;
    outcome?: "refused" | "accepted" | "inconclusive" | "mock";
    refused: boolean;
    target: string;
} & {
};
export type AuthContext = {
    account_tier: "standard" | "gold" | "platinum" | "enterprise";
    auth_status: "approved" | "declined" | "referral";
    cardholder_name: string | null;
    is_fraud: boolean;
    is_hero_cohort: boolean;
    label_source: string;
    merchant_city: string | null;
    merchant_name: string | null;
    merchant_utc_offset_min: number;
    received_at?: string | null;
    response_code: string;
    rules_fired: string[];
    tenure_days: number;
} & {
};
export type AuthorizationOut = {
    context: AuthContext;
    request: ScoringRequest;
    response: ScoringResponse;
} & {
};
export type BudgetAdminOut = {
    budget_window: string;
    price_label: string;
    requests: BudgetRequestOut[];
    rows: BudgetAdminRow[];
} & {
};
export type BudgetAdminRow = {
    ceiling_tokens: number;
    ceiling_usd: number;
    halted: boolean;
    is_fleet?: boolean;
    principal: string;
    spent_tokens: number;
    spent_usd: number;
} & {
};
export type BudgetApproveIn = {
    reason: string;
} & {
};
export type BudgetOut = {
    base_ceiling: number;
    budget_window: string;
    ceiling: number;
    ceiling_usd: number;
    granted_today: number;
    halted: boolean;
    is_approver?: boolean;
    latest?: BudgetRequestOut | null;
    pending?: BudgetRequestOut | null;
    persistence?: string;
    person: string;
    price_label: string;
    record_attached?: boolean;
    usd: number;
    used: number;
} & {
};
export type BudgetRequestIn = {
    reason: string;
    tokens: number;
} & {
};
export type BudgetRequestOut = {
    already_decided?: boolean;
    budget_window: string;
    decided_at?: string | null;
    decided_by?: string;
    decision_reason?: string;
    deduplicated?: boolean;
    expires_at: string;
    principal: string;
    reason: string;
    request_id: string;
    requested_at: string;
    requested_by: string;
    self_approved?: boolean;
    status: string;
    tokens: number;
} & {
};
export type CaseNoteOut = {
    authorization_id: number;
    citations: NoteCitation[];
    data_mode: "mock" | "live";
    fallback_reason: "rejected" | "model_error" | "no_recording" | "budget_spent" | null;
    model: string | null;
    rejected_numbers: string[];
    source: "AI Gateway" | "mock fixture" | "response only";
    text: string;
} & {
};
export type CasesOut = {
    catch_baseline: number;
    catch_inhouse: number;
    fdr_baseline: number;
    fdr_inhouse: number;
    n_fraud: number;
    n_good: number;
    relative_reduction: number;
    rows: T4SegmentRow[];
    segment_codes: string[];
    source: "fraud_ops.t4_offline_result" | "mock fixture";
    t4_run_id: string;
    t_star: number;
    window: string;
} & {
};
export type ChatAnswerOut = {
    citations: ChatCitation[];
    data_mode: "mock" | "live";
    fallback_reason: "rejected" | "model_error" | "no_recording" | "turn_limit" | "budget_spent" | null;
    model: string | null;
    question: string;
    refused: boolean;
    rejected_numbers: string[];
    source: "AI Gateway" | "mock fixture" | "no answer";
    synthetic_data: boolean;
    text: string;
    tokens: number;
    tool_calls: ChatToolCallOut[];
} & {
};
export type ChatCitation = {
    call_id: string;
    field: string;
    number: string;
    tool: string;
} & {
};
export type ChatContext = {
    authorization_id?: number | null;
    injector_pick_id?: string | null;
    proposal_id?: string | null;
    route?: string;
} & {
};
export type ChatIn = {
    context?: ChatContext | null;
    history?: ChatTurnIn[];
    question: string;
} & {
};
export type ChatSuggestionsOut = {
    data_mode: "mock" | "live";
    suggestions: string[];
} & {
};
export type ChatToolCallOut = {
    arguments: Record<string, unknown>;
    call_id: string;
    name: string;
    ok: boolean;
    result: unknown;
    source: string;
} & {
};
export type ChatTurnIn = {
    content: string;
    role: "user" | "assistant";
} & {
};
export type CohortMetric = {
    declined_fraud: number;
    declined_good: number;
    false_decline_rate: number;
    fraud_catch: number | null;
    n_fraud: number;
    n_good: number;
    score_source: string;
} & {
};
export type CohortOut = {
    hero_segments: string[];
    matrix_catch: number;
    source: "fraud_ops.t4_source_matrix" | "mock fixture";
    sources: CohortMetric[];
    t4_run_id: string;
    window: string;
} & {
};
export type ComparisonOut = {
    hero_segments: string[];
    segments: SegmentMetric[];
    sources: string[];
    window: string;
} & {
};
export type DemoResetOut = {
    run_id: number | null;
    started_at: string;
    state: "queued" | "running" | "succeeded" | "failed";
} & {
};
export type DemoResetStatusOut = {
    run_id?: number | null;
    started_at?: string | null;
    state: "none" | "queued" | "running" | "succeeded" | "failed";
} & {
};
export interface ErrorOut {
    detail?: string | null;
    error: string;
}
export type FeedOut = {
    cursor: number;
    data_mode: "mock" | "live";
    items: AuthorizationOut[];
    routing_version: string;
    run_id?: string | null;
    streaming: boolean;
    total: number;
} & {
};
export type FeedStateOut = {
    cursor: number;
    streaming: boolean;
} & {
};
export type FeedSummaryOut = {
    cursor: number;
    declined_good: number;
    in_view: number;
    interchange_lost: number;
    interchange_rate: number;
} & {
};
export type GenieAnswerOut = {
    conversation_id: string | null;
    data_mode: "mock" | "live";
    message_id: string | null;
    queries: GenieQueryOut[];
    source: "mock fixture" | "Genie space";
    space_id: string;
    space_url: string;
    suggested_questions: string[];
    text: string | null;
} & {
};
export type GenieAskIn = {
    conversation_id?: string | null;
    question: string;
} & {
};
export type GenieQueryOut = {
    columns: string[];
    description: string | null;
    row_count: number;
    rows: (string | null)[][];
    sql: string;
    title: string | null;
    truncated: boolean;
} & {
};
export type GenieSpaceOut = {
    data_mode: "mock" | "live";
    space_id: string;
    space_url: string;
    suggestions: string[];
} & {
};
export interface HTTPValidationError {
    detail?: ValidationError[];
}
export type InhouseReason = {
    contribution: number;
    direction: "raises_risk" | "lowers_risk";
    feature: string;
    value: number;
} & {
};
export type InjectOut = {
    item: AuthorizationOut;
    pick_id: string;
    picked_at: RecordedResponse;
} & {
};
export type MeOut = {
    data_mode: "mock" | "live";
    email: string;
    groups?: string[];
    name: string;
    roles?: ("approver" | "auditor")[];
    routing_role?: "approver" | null;
    runs_on?: boolean;
    source: "headers" | "mock_default";
} & {
};
export type MemoryRecallOut = {
    decided?: number;
    label?: string | null;
    overrides?: number;
    proposal_id: string;
    recall?: string | null;
} & {
};
export type NoteCitation = {
    field: string;
    number: string;
} & {
};
export type OpenRunsOut = {
    runs: RunOut[];
} & {
};
export type OverrideIn = {
    proposal_hash: string;
    reason: string;
} & {
};
export type OverrideOut = {
    already_recorded?: boolean;
    override_id: string;
    recorded_at: string;
    recorded_by: string;
} & {
};
export type OverrideRecordOut = {
    decision: string;
    override_id: string;
    proposal_hash: string;
    proposal_id: string;
    reason: string;
    recommendation: string;
    recorded_at: string;
    recorded_by: string;
} & {
};
export type OverridesOut = {
    overrides: OverrideRecordOut[];
} & {
};
export type ProposalOut = {
    applied_routing_version?: string | null;
    approval?: Approval | null;
    created_at: string;
    current_rows: RoutingRow[];
    finding: string;
    proposal_hash: string;
    proposal_id: string;
    proposed_by: string;
    proposed_rows: RoutingRow[];
    quorum?: QuorumOut | null;
    replay: Replay;
    segment_codes: string[];
    status: "pending_approval" | "approved" | "superseded";
    superseded_reason?: string | null;
    title: string;
    trail: TrailRow[];
} & {
};
export type ProposalsOut = {
    proposals: ProposalOut[];
} & {
};
export type QueueItem = {
    action_href: string;
    action_label: string;
    detail: string;
    id: string;
    kind: "proposal" | "false_decline";
    source: string;
    title: string;
} & {
};
export type QueueOut = {
    data_mode: "mock" | "live";
    items: QueueItem[];
} & {
};
export type QuorumOut = {
    approved_by: string[];
    expires_at: string;
    needed: number;
} & {
};
export type ReconstructionOut = {
    after_rows: Record<string, unknown>[];
    after_version: string;
    approval_digest: string;
    approver_email: string;
    approver_subject: string;
    before_rows: Record<string, unknown>[];
    before_version: string;
    executed_at: string;
    idempotency_key: string;
    kit_proposal_digest: string;
    proposal_digest: string;
    proposal_id: string;
    proposer_subject: string;
    recovered: boolean;
    source: "approval record, audit and proposal" | "mock fixture";
} & {
};
export type RecordedResponse = {
    deciding_score: number;
    deciding_source: string;
    decline_threshold: number;
    issuer_score: number;
    recommendation: "approve" | "review" | "decline";
    routing_version: string;
} & {
};
export type Refusal = {
    at: string;
    error_class: string;
    layer: "approval_broker" | "uc_grant" | "lakebase_role";
    message: string;
} & {
};
export type Replay = {
    approvals_recovered: number;
    avg_fraud_amount: number;
    avg_ticket: number;
    fraud_caught_baseline: number;
    fraud_caught_proposed: number;
    fraud_loss_delta: number;
    interchange_rate: number;
    representative: boolean;
    revenue_kept: number;
    window: string;
} & {
};
export type RoutingOut = {
    routing_version: string;
    rows: RoutingRow[];
} & {
};
export type RoutingRow = {
    deciding_source: string;
    decline_threshold: number;
    fraud_rule_id: number;
    review_threshold: number;
    rule_version_id: number;
    segment_code: string;
    static_rules: Record<string, unknown>[];
    updated_at: string | null;
    version_number: string;
} & {
};
export type RoutingWriteIn = {
    approval_id?: string | null;
    proposal_id: string;
} & {
};
export type RoutingWriteOut = {
    approval_id: string;
    routing_version: string;
    segment_codes: string[];
} & {
};
export type RunJoinIn = {
    hat: "viewer" | "auditor" | "co_approver";
    run: string;
} & {
};
export type RunJoinOut = {
    code?: string | null;
    expires_at?: string | null;
    hat?: "viewer" | "auditor" | "co_approver" | null;
    message?: string | null;
    requested_at?: string | null;
    run_id?: string | null;
    run_name?: string | null;
    state: "none" | "queued" | "joined" | "refused" | "ended";
} & {
};
export type RunOut = {
    expires_at?: string | null;
    lakebase_branch?: string | null;
    message?: string | null;
    presenter?: string | null;
    run_id?: string | null;
    run_name?: string | null;
    started_at?: string | null;
    state: "none" | "queued" | "started" | "refused" | "ended";
} & {
};
export type ScoringRequest = {
    amount_requested: number;
    authorization_id: number;
    card_type: "credit" | "debit" | "prepaid" | "commercial" | "corporate";
    cardholder_account_id: number;
    currency_code: string;
    is_card_present: boolean;
    is_cross_border: boolean;
    merchant_category_code: string;
    network_di_reason_code: string;
    network_di_score: number;
    pan_record_id: number;
    payment_channel: "pos" | "online" | "mobile";
    replay_ref?: string | null;
    request_timestamp: string;
} & {
};
export type ScoringResponse = {
    authorization_id: number;
    deciding_source: "network_di_rules" | "network_di" | "plaid" | "ews" | "issuer_inhouse";
    decline_threshold: number;
    disclaimer: string;
    feature_age_ms: number;
    feature_set_hash: string;
    feature_source: string;
    inhouse_base_value: number;
    inhouse_margin: number;
    inhouse_reasons: InhouseReason[];
    model_version: string;
    recommendation: "approve" | "decline" | "review";
    review_threshold: number;
    routing_version: string;
    rule_version_id: number;
    scores: SourceScore[];
    segment_code: string;
    timing_ms: TimingMs;
} & {
};
export type SegmentMetric = {
    approval_rate: number;
    declined_fraud: number;
    declined_good: number;
    false_decline_rate: number;
    fraud_catch: number | null;
    is_hero_segment: boolean;
    n_auth: number;
    n_fraud: number;
    n_good: number;
    score_source: string;
    segment_code: string;
} & {
};
export type SourceMatrixOut = {
    hero_segments: string[];
    matrix_catch: number;
    rows: SourceMatrixRow[];
    source: "fraud_ops.t4_source_matrix" | "mock fixture";
    sources: string[];
    t4_run_id: string;
    window: string;
} & {
};
export type SourceMatrixRow = {
    catch: number | null;
    fdr: number | null;
    is_lowest_fdr: boolean;
    n_fraud: number;
    n_good: number;
    segment_code: string;
    source: string;
    threshold_used: number;
} & {
};
export type SourceScore = {
    reason_code: string;
    score: number;
    score_band: "low" | "medium" | "high" | "critical";
    simulated: boolean;
    source: "network_di" | "plaid" | "ews" | "issuer_inhouse";
} & {
};
export type SpendOperator = {
    ceiling: number;
    operator: string;
    tokens: number;
    usd: number | null;
} & {
};
export type SpendOut = {
    agent: SpendOperator | null;
    agent_run_id: number | null;
    agent_run_outcome?: string | null;
    agent_run_state?: "queued" | "running" | "succeeded" | "failed" | null;
    agent_spent?: SpendOperator | null;
    agent_spent_run_id?: number | null;
    app_total_tokens: number;
    app_total_usd?: number | null;
    persistence?: string;
    source: string;
    usd_per_1k_tokens: number | null;
    usd_rate_source?: string | null;
    window?: string;
    you: SpendOperator;
} & {
};
export type StandupOut = {
    data_mode: "mock" | "live";
    for_user: string;
    rejected_numbers: string[];
    sentences: StandupSentence[];
    source: "template" | "model";
    text: string;
    waiting_on_you: number;
} & {
};
export type StandupSentence = {
    numbers: string[];
    source: string;
    text: string;
} & {
};
export type T4HeadlineOut = {
    catch_baseline: number;
    catch_inhouse: number;
    false_decline_baseline: number;
    false_decline_inhouse: number;
    relative_reduction: number;
    run_id: string;
    run_ts: string;
    source: string;
} & {
};
export type T4SegmentRow = {
    catch_baseline: number;
    catch_inhouse: number;
    fdr_baseline: number;
    fdr_inhouse: number;
    n_fraud: number;
    n_good: number;
    segment_code: string;
} & {
};
export type TimingMs = {
    feature_lookup: number;
    model: number;
    routing: number;
    server_total: number;
} & {
};
export type TrailCheck = {
    detail: string;
    kind: "digest" | "agent_step" | "approval_audit" | "routing_write" | "row_hash";
    status: "passed" | "failed" | "not_checked";
} & {
};
export type TrailRow = {
    actor_identity?: string | null;
    check?: TrailCheck | null;
    content_hash: string;
    event: string;
    is_agent?: boolean;
    seq: number;
    source: string;
    time: string;
} & {
};
export interface ValidationError {
    ctx?: Record<string, unknown>;
    input?: unknown;
    loc: (string | number)[];
    msg: string;
    type: string;
}
export interface VersionOut {
    version: string;
}
export type WakeStageOut = {
    key: "compute" | "data" | "desk";
    ms?: number | null;
    state: "pending" | "active" | "done" | "failed";
} & {
};
export type WakeStatusOut = {
    cold?: boolean;
    epoch?: number;
    stages: WakeStageOut[];
    started_at?: string | null;
} & {
};
export const runAgent = async (options?: RequestInit): Promise<{
    data: AgentRunOut;
}> =>{
    const res = await fetch("/api/agent/run", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useRunAgent(options?: {
    mutation?: UseMutationOptions<{
        data: AgentRunOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>runAgent(),
        ...options?.mutation
    });
}
export const latestAgentRun = async (options?: RequestInit): Promise<{
    data: AgentRunOut;
}> =>{
    const res = await fetch("/api/agent/runs/latest", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const latestAgentRunKey = ()=>{
    return [
        "/api/agent/runs/latest"
    ] as const;
};
export function useLatestAgentRun<TData = {
    data: AgentRunOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: AgentRunOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: latestAgentRunKey(),
        queryFn: ()=>latestAgentRun(),
        ...options?.query
    });
}
export function useLatestAgentRunSuspense<TData = {
    data: AgentRunOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: AgentRunOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: latestAgentRunKey(),
        queryFn: ()=>latestAgentRun(),
        ...options?.query
    });
}
export interface AgentRunStepsParams {
    run_id: number;
}
export const agentRunSteps = async (params: AgentRunStepsParams, options?: RequestInit): Promise<{
    data: AgentStepsOut;
}> =>{
    const res = await fetch(`/api/agent/runs/${params.run_id}/steps`, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const agentRunStepsKey = (params?: AgentRunStepsParams)=>{
    return [
        "/api/agent/runs/{run_id}/steps",
        params
    ] as const;
};
export function useAgentRunSteps<TData = {
    data: AgentStepsOut;
}>(options: {
    params: AgentRunStepsParams;
    query?: Omit<UseQueryOptions<{
        data: AgentStepsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: agentRunStepsKey(options.params),
        queryFn: ()=>agentRunSteps(options.params),
        ...options?.query
    });
}
export function useAgentRunStepsSuspense<TData = {
    data: AgentStepsOut;
}>(options: {
    params: AgentRunStepsParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: AgentStepsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: agentRunStepsKey(options.params),
        queryFn: ()=>agentRunSteps(options.params),
        ...options?.query
    });
}
export const assets = async (options?: RequestInit): Promise<{
    data: AssetsOut;
}> =>{
    const res = await fetch("/api/assets", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const assetsKey = ()=>{
    return [
        "/api/assets"
    ] as const;
};
export function useAssets<TData = {
    data: AssetsOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: AssetsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: assetsKey(),
        queryFn: ()=>assets(),
        ...options?.query
    });
}
export function useAssetsSuspense<TData = {
    data: AssetsOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: AssetsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: assetsKey(),
        queryFn: ()=>assets(),
        ...options?.query
    });
}
export const auditorVerify = async (options?: RequestInit): Promise<{
    data: AuditorVerifyOut;
}> =>{
    const res = await fetch("/api/auditor/verify", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAuditorVerify(options?: {
    mutation?: UseMutationOptions<{
        data: AuditorVerifyOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>auditorVerify(),
        ...options?.mutation
    });
}
export interface GetAuthorizationParams {
    authorization_id: number;
}
export const getAuthorization = async (params: GetAuthorizationParams, options?: RequestInit): Promise<{
    data: AuthorizationOut;
}> =>{
    const res = await fetch(`/api/auth/${params.authorization_id}`, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getAuthorizationKey = (params?: GetAuthorizationParams)=>{
    return [
        "/api/auth/{authorization_id}",
        params
    ] as const;
};
export function useGetAuthorization<TData = {
    data: AuthorizationOut;
}>(options: {
    params: GetAuthorizationParams;
    query?: Omit<UseQueryOptions<{
        data: AuthorizationOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getAuthorizationKey(options.params),
        queryFn: ()=>getAuthorization(options.params),
        ...options?.query
    });
}
export function useGetAuthorizationSuspense<TData = {
    data: AuthorizationOut;
}>(options: {
    params: GetAuthorizationParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: AuthorizationOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getAuthorizationKey(options.params),
        queryFn: ()=>getAuthorization(options.params),
        ...options?.query
    });
}
export interface ExplainDeclineParams {
    authorization_id: number;
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const explainDecline = async (params: ExplainDeclineParams, options?: RequestInit): Promise<{
    data: CaseNoteOut;
}> =>{
    const res = await fetch(`/api/auth/${params.authorization_id}/note`, {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const explainDeclineKey = (params?: ExplainDeclineParams)=>{
    return [
        "/api/auth/{authorization_id}/note",
        params
    ] as const;
};
export function useExplainDecline<TData = {
    data: CaseNoteOut;
}>(options: {
    params: ExplainDeclineParams;
    query?: Omit<UseQueryOptions<{
        data: CaseNoteOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: explainDeclineKey(options.params),
        queryFn: ()=>explainDecline(options.params),
        ...options?.query
    });
}
export function useExplainDeclineSuspense<TData = {
    data: CaseNoteOut;
}>(options: {
    params: ExplainDeclineParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: CaseNoteOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: explainDeclineKey(options.params),
        queryFn: ()=>explainDecline(options.params),
        ...options?.query
    });
}
export interface GetBudgetParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const getBudget = async (params?: GetBudgetParams, options?: RequestInit): Promise<{
    data: BudgetOut;
}> =>{
    const res = await fetch("/api/budget", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getBudgetKey = (params?: GetBudgetParams)=>{
    return [
        "/api/budget",
        params
    ] as const;
};
export function useGetBudget<TData = {
    data: BudgetOut;
}>(options?: {
    params?: GetBudgetParams;
    query?: Omit<UseQueryOptions<{
        data: BudgetOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getBudgetKey(options?.params),
        queryFn: ()=>getBudget(options?.params),
        ...options?.query
    });
}
export function useGetBudgetSuspense<TData = {
    data: BudgetOut;
}>(options?: {
    params?: GetBudgetParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: BudgetOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getBudgetKey(options?.params),
        queryFn: ()=>getBudget(options?.params),
        ...options?.query
    });
}
export const getBudgetAdmin = async (options?: RequestInit): Promise<{
    data: BudgetAdminOut;
}> =>{
    const res = await fetch("/api/budget/admin", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getBudgetAdminKey = ()=>{
    return [
        "/api/budget/admin"
    ] as const;
};
export function useGetBudgetAdmin<TData = {
    data: BudgetAdminOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: BudgetAdminOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getBudgetAdminKey(),
        queryFn: ()=>getBudgetAdmin(),
        ...options?.query
    });
}
export function useGetBudgetAdminSuspense<TData = {
    data: BudgetAdminOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: BudgetAdminOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getBudgetAdminKey(),
        queryFn: ()=>getBudgetAdmin(),
        ...options?.query
    });
}
export interface RequestBudgetParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const requestBudget = async (data: BudgetRequestIn, params?: RequestBudgetParams, options?: RequestInit): Promise<{
    data: BudgetRequestOut;
}> =>{
    const res = await fetch("/api/budget/requests", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useRequestBudget(options?: {
    mutation?: UseMutationOptions<{
        data: BudgetRequestOut;
    }, ApiError, {
        params: RequestBudgetParams;
        data: BudgetRequestIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>requestBudget(vars.data, vars.params),
        ...options?.mutation
    });
}
export interface ApproveBudgetRequestParams {
    budget_request_id: string;
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const approveBudgetRequest = async (params: ApproveBudgetRequestParams, data: BudgetApproveIn, options?: RequestInit): Promise<{
    data: BudgetRequestOut;
}> =>{
    const res = await fetch(`/api/budget/requests/${params.budget_request_id}/approve`, {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useApproveBudgetRequest(options?: {
    mutation?: UseMutationOptions<{
        data: BudgetRequestOut;
    }, ApiError, {
        params: ApproveBudgetRequestParams;
        data: BudgetApproveIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>approveBudgetRequest(vars.params, vars.data),
        ...options?.mutation
    });
}
export interface GetCasesParams {
    segment_code: string;
}
export const getCases = async (params: GetCasesParams, options?: RequestInit): Promise<{
    data: CasesOut;
}> =>{
    const res = await fetch(`/api/cases/${params.segment_code}`, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getCasesKey = (params?: GetCasesParams)=>{
    return [
        "/api/cases/{segment_code}",
        params
    ] as const;
};
export function useGetCases<TData = {
    data: CasesOut;
}>(options: {
    params: GetCasesParams;
    query?: Omit<UseQueryOptions<{
        data: CasesOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getCasesKey(options.params),
        queryFn: ()=>getCases(options.params),
        ...options?.query
    });
}
export function useGetCasesSuspense<TData = {
    data: CasesOut;
}>(options: {
    params: GetCasesParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: CasesOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getCasesKey(options.params),
        queryFn: ()=>getCases(options.params),
        ...options?.query
    });
}
export interface AnalystChatParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const analystChat = async (data: ChatIn, params?: AnalystChatParams, options?: RequestInit): Promise<{
    data: ChatAnswerOut;
}> =>{
    const res = await fetch("/api/chat", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAnalystChat(options?: {
    mutation?: UseMutationOptions<{
        data: ChatAnswerOut;
    }, ApiError, {
        params: AnalystChatParams;
        data: ChatIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>analystChat(vars.data, vars.params),
        ...options?.mutation
    });
}
export const chatSuggestions = async (options?: RequestInit): Promise<{
    data: ChatSuggestionsOut;
}> =>{
    const res = await fetch("/api/chat/suggestions", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const chatSuggestionsKey = ()=>{
    return [
        "/api/chat/suggestions"
    ] as const;
};
export function useChatSuggestions<TData = {
    data: ChatSuggestionsOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ChatSuggestionsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: chatSuggestionsKey(),
        queryFn: ()=>chatSuggestions(),
        ...options?.query
    });
}
export function useChatSuggestionsSuspense<TData = {
    data: ChatSuggestionsOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ChatSuggestionsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: chatSuggestionsKey(),
        queryFn: ()=>chatSuggestions(),
        ...options?.query
    });
}
export const getComparison = async (options?: RequestInit): Promise<{
    data: ComparisonOut;
}> =>{
    const res = await fetch("/api/comparison", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getComparisonKey = ()=>{
    return [
        "/api/comparison"
    ] as const;
};
export function useGetComparison<TData = {
    data: ComparisonOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ComparisonOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getComparisonKey(),
        queryFn: ()=>getComparison(),
        ...options?.query
    });
}
export function useGetComparisonSuspense<TData = {
    data: ComparisonOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ComparisonOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getComparisonKey(),
        queryFn: ()=>getComparison(),
        ...options?.query
    });
}
export const getCohort = async (options?: RequestInit): Promise<{
    data: CohortOut;
}> =>{
    const res = await fetch("/api/comparison/cohort", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getCohortKey = ()=>{
    return [
        "/api/comparison/cohort"
    ] as const;
};
export function useGetCohort<TData = {
    data: CohortOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: CohortOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getCohortKey(),
        queryFn: ()=>getCohort(),
        ...options?.query
    });
}
export function useGetCohortSuspense<TData = {
    data: CohortOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: CohortOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getCohortKey(),
        queryFn: ()=>getCohort(),
        ...options?.query
    });
}
export const getT4Headline = async (options?: RequestInit): Promise<{
    data: T4HeadlineOut;
}> =>{
    const res = await fetch("/api/comparison/t4", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getT4HeadlineKey = ()=>{
    return [
        "/api/comparison/t4"
    ] as const;
};
export function useGetT4Headline<TData = {
    data: T4HeadlineOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: T4HeadlineOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getT4HeadlineKey(),
        queryFn: ()=>getT4Headline(),
        ...options?.query
    });
}
export function useGetT4HeadlineSuspense<TData = {
    data: T4HeadlineOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: T4HeadlineOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getT4HeadlineKey(),
        queryFn: ()=>getT4Headline(),
        ...options?.query
    });
}
export interface StartDemoResetParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const startDemoReset = async (params?: StartDemoResetParams, options?: RequestInit): Promise<{
    data: DemoResetOut;
}> =>{
    const res = await fetch("/api/demo/reset", {
        ...options,
        method: "POST",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useStartDemoReset(options?: {
    mutation?: UseMutationOptions<{
        data: DemoResetOut;
    }, ApiError, {
        params: StartDemoResetParams;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>startDemoReset(vars.params),
        ...options?.mutation
    });
}
export const demoResetStatus = async (options?: RequestInit): Promise<{
    data: DemoResetStatusOut;
}> =>{
    const res = await fetch("/api/demo/reset/status", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const demoResetStatusKey = ()=>{
    return [
        "/api/demo/reset/status"
    ] as const;
};
export function useDemoResetStatus<TData = {
    data: DemoResetStatusOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: DemoResetStatusOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: demoResetStatusKey(),
        queryFn: ()=>demoResetStatus(),
        ...options?.query
    });
}
export function useDemoResetStatusSuspense<TData = {
    data: DemoResetStatusOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: DemoResetStatusOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: demoResetStatusKey(),
        queryFn: ()=>demoResetStatus(),
        ...options?.query
    });
}
export interface GetFeedParams {
    limit?: number;
}
export const getFeed = async (params?: GetFeedParams, options?: RequestInit): Promise<{
    data: FeedOut;
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.limit != null) searchParams.set("limit", String(params?.limit));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/feed?${queryString}` : "/api/feed";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getFeedKey = (params?: GetFeedParams)=>{
    return [
        "/api/feed",
        params
    ] as const;
};
export function useGetFeed<TData = {
    data: FeedOut;
}>(options?: {
    params?: GetFeedParams;
    query?: Omit<UseQueryOptions<{
        data: FeedOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getFeedKey(options?.params),
        queryFn: ()=>getFeed(options?.params),
        ...options?.query
    });
}
export function useGetFeedSuspense<TData = {
    data: FeedOut;
}>(options?: {
    params?: GetFeedParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: FeedOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getFeedKey(options?.params),
        queryFn: ()=>getFeed(options?.params),
        ...options?.query
    });
}
export const injectNext = async (options?: RequestInit): Promise<{
    data: InjectOut;
}> =>{
    const res = await fetch("/api/feed/inject-next", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useInjectNext(options?: {
    mutation?: UseMutationOptions<{
        data: InjectOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>injectNext(),
        ...options?.mutation
    });
}
export const startFeed = async (options?: RequestInit): Promise<{
    data: FeedStateOut;
}> =>{
    const res = await fetch("/api/feed/start", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useStartFeed(options?: {
    mutation?: UseMutationOptions<{
        data: FeedStateOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>startFeed(),
        ...options?.mutation
    });
}
export const stopFeed = async (options?: RequestInit): Promise<{
    data: FeedStateOut;
}> =>{
    const res = await fetch("/api/feed/stop", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useStopFeed(options?: {
    mutation?: UseMutationOptions<{
        data: FeedStateOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>stopFeed(),
        ...options?.mutation
    });
}
export interface GetFeedSummaryParams {
    limit?: number;
}
export const getFeedSummary = async (params?: GetFeedSummaryParams, options?: RequestInit): Promise<{
    data: FeedSummaryOut;
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.limit != null) searchParams.set("limit", String(params?.limit));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/feed/summary?${queryString}` : "/api/feed/summary";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getFeedSummaryKey = (params?: GetFeedSummaryParams)=>{
    return [
        "/api/feed/summary",
        params
    ] as const;
};
export function useGetFeedSummary<TData = {
    data: FeedSummaryOut;
}>(options?: {
    params?: GetFeedSummaryParams;
    query?: Omit<UseQueryOptions<{
        data: FeedSummaryOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getFeedSummaryKey(options?.params),
        queryFn: ()=>getFeedSummary(options?.params),
        ...options?.query
    });
}
export function useGetFeedSummarySuspense<TData = {
    data: FeedSummaryOut;
}>(options?: {
    params?: GetFeedSummaryParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: FeedSummaryOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getFeedSummaryKey(options?.params),
        queryFn: ()=>getFeedSummary(options?.params),
        ...options?.query
    });
}
export const askGenie = async (data: GenieAskIn, options?: RequestInit): Promise<{
    data: GenieAnswerOut;
}> =>{
    const res = await fetch("/api/genie/ask", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAskGenie(options?: {
    mutation?: UseMutationOptions<{
        data: GenieAnswerOut;
    }, ApiError, GenieAskIn>;
}) {
    return useMutation({
        mutationFn: (data)=>askGenie(data),
        ...options?.mutation
    });
}
export const genieSpace = async (options?: RequestInit): Promise<{
    data: GenieSpaceOut;
}> =>{
    const res = await fetch("/api/genie/space", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const genieSpaceKey = ()=>{
    return [
        "/api/genie/space"
    ] as const;
};
export function useGenieSpace<TData = {
    data: GenieSpaceOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: GenieSpaceOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: genieSpaceKey(),
        queryFn: ()=>genieSpace(),
        ...options?.query
    });
}
export function useGenieSpaceSuspense<TData = {
    data: GenieSpaceOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: GenieSpaceOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: genieSpaceKey(),
        queryFn: ()=>genieSpace(),
        ...options?.query
    });
}
export interface MeParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const me = async (params?: MeParams, options?: RequestInit): Promise<{
    data: MeOut;
}> =>{
    const res = await fetch("/api/me", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const meKey = (params?: MeParams)=>{
    return [
        "/api/me",
        params
    ] as const;
};
export function useMe<TData = {
    data: MeOut;
}>(options?: {
    params?: MeParams;
    query?: Omit<UseQueryOptions<{
        data: MeOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: meKey(options?.params),
        queryFn: ()=>me(options?.params),
        ...options?.query
    });
}
export function useMeSuspense<TData = {
    data: MeOut;
}>(options?: {
    params?: MeParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: MeOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: meKey(options?.params),
        queryFn: ()=>me(options?.params),
        ...options?.query
    });
}
export const listOverrides = async (options?: RequestInit): Promise<{
    data: OverridesOut;
}> =>{
    const res = await fetch("/api/overrides", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listOverridesKey = ()=>{
    return [
        "/api/overrides"
    ] as const;
};
export function useListOverrides<TData = {
    data: OverridesOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: OverridesOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listOverridesKey(),
        queryFn: ()=>listOverrides(),
        ...options?.query
    });
}
export function useListOverridesSuspense<TData = {
    data: OverridesOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: OverridesOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listOverridesKey(),
        queryFn: ()=>listOverrides(),
        ...options?.query
    });
}
export const listProposals = async (options?: RequestInit): Promise<{
    data: ProposalsOut;
}> =>{
    const res = await fetch("/api/proposals", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listProposalsKey = ()=>{
    return [
        "/api/proposals"
    ] as const;
};
export function useListProposals<TData = {
    data: ProposalsOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ProposalsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listProposalsKey(),
        queryFn: ()=>listProposals(),
        ...options?.query
    });
}
export function useListProposalsSuspense<TData = {
    data: ProposalsOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ProposalsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listProposalsKey(),
        queryFn: ()=>listProposals(),
        ...options?.query
    });
}
export interface ApproveProposalParams {
    proposal_id: string;
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const approveProposal = async (params: ApproveProposalParams, data: ApproveIn, options?: RequestInit): Promise<{
    data: ApproveOut;
}> =>{
    const res = await fetch(`/api/proposals/${params.proposal_id}/approve`, {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useApproveProposal(options?: {
    mutation?: UseMutationOptions<{
        data: ApproveOut;
    }, ApiError, {
        params: ApproveProposalParams;
        data: ApproveIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>approveProposal(vars.params, vars.data),
        ...options?.mutation
    });
}
export interface OverrideProposalParams {
    proposal_id: string;
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const overrideProposal = async (params: OverrideProposalParams, data: OverrideIn, options?: RequestInit): Promise<{
    data: OverrideOut;
}> =>{
    const res = await fetch(`/api/proposals/${params.proposal_id}/override`, {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useOverrideProposal(options?: {
    mutation?: UseMutationOptions<{
        data: OverrideOut;
    }, ApiError, {
        params: OverrideProposalParams;
        data: OverrideIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>overrideProposal(vars.params, vars.data),
        ...options?.mutation
    });
}
export interface RecallForProposalParams {
    proposal_id: string;
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const recallForProposal = async (params: RecallForProposalParams, options?: RequestInit): Promise<{
    data: MemoryRecallOut;
}> =>{
    const res = await fetch(`/api/proposals/${params.proposal_id}/recall`, {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const recallForProposalKey = (params?: RecallForProposalParams)=>{
    return [
        "/api/proposals/{proposal_id}/recall",
        params
    ] as const;
};
export function useRecallForProposal<TData = {
    data: MemoryRecallOut;
}>(options: {
    params: RecallForProposalParams;
    query?: Omit<UseQueryOptions<{
        data: MemoryRecallOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: recallForProposalKey(options.params),
        queryFn: ()=>recallForProposal(options.params),
        ...options?.query
    });
}
export function useRecallForProposalSuspense<TData = {
    data: MemoryRecallOut;
}>(options: {
    params: RecallForProposalParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: MemoryRecallOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: recallForProposalKey(options.params),
        queryFn: ()=>recallForProposal(options.params),
        ...options?.query
    });
}
export interface ReconstructChangeParams {
    proposal_id: string;
}
export const reconstructChange = async (params: ReconstructChangeParams, options?: RequestInit): Promise<{
    data: ReconstructionOut;
}> =>{
    const res = await fetch(`/api/proposals/${params.proposal_id}/reconstruct`, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const reconstructChangeKey = (params?: ReconstructChangeParams)=>{
    return [
        "/api/proposals/{proposal_id}/reconstruct",
        params
    ] as const;
};
export function useReconstructChange<TData = {
    data: ReconstructionOut;
}>(options: {
    params: ReconstructChangeParams;
    query?: Omit<UseQueryOptions<{
        data: ReconstructionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: reconstructChangeKey(options.params),
        queryFn: ()=>reconstructChange(options.params),
        ...options?.query
    });
}
export function useReconstructChangeSuspense<TData = {
    data: ReconstructionOut;
}>(options: {
    params: ReconstructChangeParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: ReconstructionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: reconstructChangeKey(options.params),
        queryFn: ()=>reconstructChange(options.params),
        ...options?.query
    });
}
export const getQueue = async (options?: RequestInit): Promise<{
    data: QueueOut;
}> =>{
    const res = await fetch("/api/queue", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getQueueKey = ()=>{
    return [
        "/api/queue"
    ] as const;
};
export function useGetQueue<TData = {
    data: QueueOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: QueueOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getQueueKey(),
        queryFn: ()=>getQueue(),
        ...options?.query
    });
}
export function useGetQueueSuspense<TData = {
    data: QueueOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: QueueOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getQueueKey(),
        queryFn: ()=>getQueue(),
        ...options?.query
    });
}
export const getRouting = async (options?: RequestInit): Promise<{
    data: RoutingOut;
}> =>{
    const res = await fetch("/api/routing", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getRoutingKey = ()=>{
    return [
        "/api/routing"
    ] as const;
};
export function useGetRouting<TData = {
    data: RoutingOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: RoutingOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getRoutingKey(),
        queryFn: ()=>getRouting(),
        ...options?.query
    });
}
export function useGetRoutingSuspense<TData = {
    data: RoutingOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: RoutingOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getRoutingKey(),
        queryFn: ()=>getRouting(),
        ...options?.query
    });
}
export const writeRouting = async (data: RoutingWriteIn, options?: RequestInit): Promise<{
    data: RoutingWriteOut;
}> =>{
    const res = await fetch("/api/routing", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useWriteRouting(options?: {
    mutation?: UseMutationOptions<{
        data: RoutingWriteOut;
    }, ApiError, RoutingWriteIn>;
}) {
    return useMutation({
        mutationFn: (data)=>writeRouting(data),
        ...options?.mutation
    });
}
export const agentAttempt = async (options?: RequestInit): Promise<{
    data: AgentAttemptOut;
}> =>{
    const res = await fetch("/api/routing/agent-attempt", {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAgentAttempt(options?: {
    mutation?: UseMutationOptions<{
        data: AgentAttemptOut;
    }, ApiError, void>;
}) {
    return useMutation({
        mutationFn: ()=>agentAttempt(),
        ...options?.mutation
    });
}
export const agentAttemptLatest = async (options?: RequestInit): Promise<{
    data: AgentAttemptOut;
}> =>{
    const res = await fetch("/api/routing/agent-attempt/latest", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const agentAttemptLatestKey = ()=>{
    return [
        "/api/routing/agent-attempt/latest"
    ] as const;
};
export function useAgentAttemptLatest<TData = {
    data: AgentAttemptOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: AgentAttemptOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: agentAttemptLatestKey(),
        queryFn: ()=>agentAttemptLatest(),
        ...options?.query
    });
}
export function useAgentAttemptLatestSuspense<TData = {
    data: AgentAttemptOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: AgentAttemptOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: agentAttemptLatestKey(),
        queryFn: ()=>agentAttemptLatest(),
        ...options?.query
    });
}
export interface AgentAttemptResultParams {
    run_id: number;
}
export const agentAttemptResult = async (params: AgentAttemptResultParams, options?: RequestInit): Promise<{
    data: AgentAttemptOut;
}> =>{
    const res = await fetch(`/api/routing/agent-attempt/${params.run_id}`, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const agentAttemptResultKey = (params?: AgentAttemptResultParams)=>{
    return [
        "/api/routing/agent-attempt/{run_id}",
        params
    ] as const;
};
export function useAgentAttemptResult<TData = {
    data: AgentAttemptOut;
}>(options: {
    params: AgentAttemptResultParams;
    query?: Omit<UseQueryOptions<{
        data: AgentAttemptOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: agentAttemptResultKey(options.params),
        queryFn: ()=>agentAttemptResult(options.params),
        ...options?.query
    });
}
export function useAgentAttemptResultSuspense<TData = {
    data: AgentAttemptOut;
}>(options: {
    params: AgentAttemptResultParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: AgentAttemptOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: agentAttemptResultKey(options.params),
        queryFn: ()=>agentAttemptResult(options.params),
        ...options?.query
    });
}
export interface MyJoinParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const myJoin = async (params?: MyJoinParams, options?: RequestInit): Promise<{
    data: RunJoinOut;
}> =>{
    const res = await fetch("/api/runs/join", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const myJoinKey = (params?: MyJoinParams)=>{
    return [
        "/api/runs/join",
        params
    ] as const;
};
export function useMyJoin<TData = {
    data: RunJoinOut;
}>(options?: {
    params?: MyJoinParams;
    query?: Omit<UseQueryOptions<{
        data: RunJoinOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: myJoinKey(options?.params),
        queryFn: ()=>myJoin(options?.params),
        ...options?.query
    });
}
export function useMyJoinSuspense<TData = {
    data: RunJoinOut;
}>(options?: {
    params?: MyJoinParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: RunJoinOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: myJoinKey(options?.params),
        queryFn: ()=>myJoin(options?.params),
        ...options?.query
    });
}
export interface JoinRunParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const joinRun = async (data: RunJoinIn, params?: JoinRunParams, options?: RequestInit): Promise<{
    data: RunJoinOut;
}> =>{
    const res = await fetch("/api/runs/join", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useJoinRun(options?: {
    mutation?: UseMutationOptions<{
        data: RunJoinOut;
    }, ApiError, {
        params: JoinRunParams;
        data: RunJoinIn;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>joinRun(vars.data, vars.params),
        ...options?.mutation
    });
}
export interface MyRunParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const myRun = async (params?: MyRunParams, options?: RequestInit): Promise<{
    data: RunOut;
}> =>{
    const res = await fetch("/api/runs/mine", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const myRunKey = (params?: MyRunParams)=>{
    return [
        "/api/runs/mine",
        params
    ] as const;
};
export function useMyRun<TData = {
    data: RunOut;
}>(options?: {
    params?: MyRunParams;
    query?: Omit<UseQueryOptions<{
        data: RunOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: myRunKey(options?.params),
        queryFn: ()=>myRun(options?.params),
        ...options?.query
    });
}
export function useMyRunSuspense<TData = {
    data: RunOut;
}>(options?: {
    params?: MyRunParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: RunOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: myRunKey(options?.params),
        queryFn: ()=>myRun(options?.params),
        ...options?.query
    });
}
export const openRuns = async (options?: RequestInit): Promise<{
    data: OpenRunsOut;
}> =>{
    const res = await fetch("/api/runs/open", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const openRunsKey = ()=>{
    return [
        "/api/runs/open"
    ] as const;
};
export function useOpenRuns<TData = {
    data: OpenRunsOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: OpenRunsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: openRunsKey(),
        queryFn: ()=>openRuns(),
        ...options?.query
    });
}
export function useOpenRunsSuspense<TData = {
    data: OpenRunsOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: OpenRunsOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: openRunsKey(),
        queryFn: ()=>openRuns(),
        ...options?.query
    });
}
export interface StartMyRunParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const startMyRun = async (params?: StartMyRunParams, options?: RequestInit): Promise<{
    data: RunOut;
}> =>{
    const res = await fetch("/api/runs/start", {
        ...options,
        method: "POST",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useStartMyRun(options?: {
    mutation?: UseMutationOptions<{
        data: RunOut;
    }, ApiError, {
        params: StartMyRunParams;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>startMyRun(vars.params),
        ...options?.mutation
    });
}
export const getSourceMatrix = async (options?: RequestInit): Promise<{
    data: SourceMatrixOut;
}> =>{
    const res = await fetch("/api/source-matrix", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getSourceMatrixKey = ()=>{
    return [
        "/api/source-matrix"
    ] as const;
};
export function useGetSourceMatrix<TData = {
    data: SourceMatrixOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: SourceMatrixOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getSourceMatrixKey(),
        queryFn: ()=>getSourceMatrix(),
        ...options?.query
    });
}
export function useGetSourceMatrixSuspense<TData = {
    data: SourceMatrixOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: SourceMatrixOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getSourceMatrixKey(),
        queryFn: ()=>getSourceMatrix(),
        ...options?.query
    });
}
export interface GetSpendParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const getSpend = async (params?: GetSpendParams, options?: RequestInit): Promise<{
    data: SpendOut;
}> =>{
    const res = await fetch("/api/spend", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getSpendKey = (params?: GetSpendParams)=>{
    return [
        "/api/spend",
        params
    ] as const;
};
export function useGetSpend<TData = {
    data: SpendOut;
}>(options?: {
    params?: GetSpendParams;
    query?: Omit<UseQueryOptions<{
        data: SpendOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getSpendKey(options?.params),
        queryFn: ()=>getSpend(options?.params),
        ...options?.query
    });
}
export function useGetSpendSuspense<TData = {
    data: SpendOut;
}>(options?: {
    params?: GetSpendParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: SpendOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getSpendKey(options?.params),
        queryFn: ()=>getSpend(options?.params),
        ...options?.query
    });
}
export interface GetStandupParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const getStandup = async (params?: GetStandupParams, options?: RequestInit): Promise<{
    data: StandupOut;
}> =>{
    const res = await fetch("/api/standup", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getStandupKey = (params?: GetStandupParams)=>{
    return [
        "/api/standup",
        params
    ] as const;
};
export function useGetStandup<TData = {
    data: StandupOut;
}>(options?: {
    params?: GetStandupParams;
    query?: Omit<UseQueryOptions<{
        data: StandupOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getStandupKey(options?.params),
        queryFn: ()=>getStandup(options?.params),
        ...options?.query
    });
}
export function useGetStandupSuspense<TData = {
    data: StandupOut;
}>(options?: {
    params?: GetStandupParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: StandupOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getStandupKey(options?.params),
        queryFn: ()=>getStandup(options?.params),
        ...options?.query
    });
}
export const version = async (options?: RequestInit): Promise<{
    data: VersionOut;
}> =>{
    const res = await fetch("/api/version", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const versionKey = ()=>{
    return [
        "/api/version"
    ] as const;
};
export function useVersion<TData = {
    data: VersionOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: VersionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: versionKey(),
        queryFn: ()=>version(),
        ...options?.query
    });
}
export function useVersionSuspense<TData = {
    data: VersionOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: VersionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: versionKey(),
        queryFn: ()=>version(),
        ...options?.query
    });
}
export const getWakeStatus = async (options?: RequestInit): Promise<{
    data: WakeStatusOut;
}> =>{
    const res = await fetch("/api/warm", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const getWakeStatusKey = ()=>{
    return [
        "/api/warm"
    ] as const;
};
export function useGetWakeStatus<TData = {
    data: WakeStatusOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: WakeStatusOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: getWakeStatusKey(),
        queryFn: ()=>getWakeStatus(),
        ...options?.query
    });
}
export function useGetWakeStatusSuspense<TData = {
    data: WakeStatusOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: WakeStatusOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: getWakeStatusKey(),
        queryFn: ()=>getWakeStatus(),
        ...options?.query
    });
}
export interface WarmDependenciesParams {
    force?: boolean;
}
export const warmDependencies = async (params?: WarmDependenciesParams, options?: RequestInit): Promise<{
    data: WakeStatusOut;
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.force != null) searchParams.set("force", String(params?.force));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/warm?${queryString}` : "/api/warm";
    const res = await fetch(url, {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useWarmDependencies(options?: {
    mutation?: UseMutationOptions<{
        data: WakeStatusOut;
    }, ApiError, {
        params: WarmDependenciesParams;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>warmDependencies(vars.params),
        ...options?.mutation
    });
}
