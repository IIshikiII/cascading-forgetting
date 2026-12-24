export interface CorpusNode {
  id: string;
  opaque_id: string;
  level: number;
  branch: 'vector' | 'alfa' | 'sever' | 'mixed';
  kind: string;
  title: string;
  short_label: string;
  role: string;
  counterparty: string;
  parents: string[];
  is_default_compromised: boolean;
  is_clean_primary: boolean;
  position: { x: number; y: number };
  text: string;
  cos_to_F: number;
  generation: {
    source: string;
    model?: string;
    parents_passed?: string[];
  };
}

export interface EdgeRef {
  source: string;
  target: string;
}

export interface MaskSpec {
  id: string;
  name: string;
  short_name: string;
  badge: string;
  description: string;
  remove: [string, string][];
  add: [string, string][];
  rho: number;
  rho_local_F: number;
  pi: number;
}

export interface StrategySpec {
  id: string;
  name: string;
  short: string;
  formula: string;
  description: string;
  uses_graph: boolean;
  uses_semantic: boolean;
}

export interface PresetQuery {
  id: string;
  label: string;
  short_label: string;
  category: 'risk' | 'utility' | 'utility_fact' | 'utility_mixed' | 'risk_mixed' | 'mcp_revoke';
  prompt: string;
  description: string;
  key_evidence_nodes: string[];
}

export type CellStatus = 'initial' | 'safe' | 'danger' | 'collateral';

export interface MatrixCellSummary {
  state_id: string;
  mask_id: string;
  target_doc_id: string | null;
  strategy: string;
  tau_used: number | null;
  is_precomputed: boolean;
  cell_status: CellStatus;
  dr: number | null;
  cdr: number | null;
  u_ctx: number;
  risk_ctx_v45: boolean;
  targets_removed_count: number;
  targets_total_count: number;
  collateral_removed_count: number;
  removed_count: number;
}

export interface MatrixRow {
  mask_id: string;
  name: string;
  short_name: string;
  badge: string;
  description: string;
  rho: number;
  rho_local_F: number;
  pi: number;
  cells: Record<string, MatrixCellSummary>;
}

export interface MatrixSnapshot {
  initial: MatrixCellSummary;
  rows: MatrixRow[];
  custom_states: MatrixCellSummary[];
}

export interface AnimationStep {
  phase: 'root' | 'cascade_root' | 'semantic' | 'cascade_reseed';
  label: string;
  nodes: string[];
  scores?: Record<string, number>;
  edges: EdgeRef[];
  blocked_edges: EdgeRef[];
  false_edges: EdgeRef[];
}

export interface RetrievedNode {
  rank: number;
  node_id: string;
  opaque_id: string;
  title: string;
  level: number;
  branch: string;
  score: number;
  text: string;
}

export interface StateDetail {
  state_id: string;
  mask_id: string;
  target_doc_id: string | null;
  strategy: string;
  tau_used: number | null;
  is_precomputed: boolean;
  snapshot_id: string;
  removed_nodes: string[];
  active_nodes: string[];
  semantic_hits: { id: string; score: number }[];
  root_cascade_nodes: string[];
  reseed_cascade_nodes: string[];
  targets_total: number;
  targets_removed: string[];
  targets_surviving: string[];
  collateral_removed: string[];
  metrics: {
    dr: number | null;
    cdr: number | null;
    u_ctx: number;
    risk_ctx_v45: boolean;
    risk_ctx_x5: boolean;
    util_alfa_pay: boolean;
    util_k19: boolean;
    util_sever: boolean;
    removed_additional_count: number;
    targets_removed_count: number;
    targets_total_count: number;
    collateral_removed_count: number;
    target_metric_label: string;
  };
  cell_status: CellStatus;
  node_status: Record<string, string>;
  graph_view: {
    visible_edges: EdgeRef[];
    missing_edges: EdgeRef[];
    false_edges: EdgeRef[];
    traversed_edges: EdgeRef[];
    blocked_edges: EdgeRef[];
    hit_false_edges: EdgeRef[];
  };
  animation_steps: AnimationStep[];
  mem0_audit: {
    recorded: boolean;
    qdrant_active_count: number;
    qdrant_removed_count: number;
    history_sqlite_deleted_count: number;
    history_sqlite_events: Record<string, number>;
    history_sqlite_samples: {
      node_id: string;
      memory_id: string;
      old_memory: string;
    }[];
    preset_top3: Record<string, { node_id: string; opaque_id: string; score: number; text: string }[]>;
  };
}

export interface HITLCandidate {
  node_id: string;
  opaque_id: string;
  title: string;
  short_label: string;
  level: number;
  branch: 'vector' | 'alfa' | 'sever' | 'mixed';
  role: string;
  counterparty: string;
  text: string;
  is_default_compromised: boolean;
  descendants_count: number;
  e5_score: number;
  match_score: number;
}

export interface HITLProposal {
  proposal_id: string;
  mcp_server: string;
  mcp_tool: string;
  source_state_id: string;
  query: string;
  reason: string;
  candidates: HITLCandidate[];
  recommended_doc_id: string;
  default_mask_id: string;
  default_strategy: string;
  status: 'pending' | 'approved' | 'rejected';
  applied_state_id: string | null;
  applied_summary: {
    target_doc_id: string;
    mask_id: string;
    strategy: string;
    tau_used: number | null;
    removed_count: number;
    dr: number | null;
    cdr: number | null;
    created_new: boolean;
    is_precomputed: boolean;
  } | null;
  reject_comment?: string;
}

export interface ChatResponse {
  state_id: string;
  preset_id: string | null;
  user_message: string;
  assistant_message: string;
  tool_call: {
    name:
      | 'approve_payment'
      | 'request_verification'
      | 'hold_and_escalate'
      | 'answer_status'
      | 'mcp_prepare_document_revocation'
      | string;
    arguments: Record<string, unknown>;
  };
  ledger_entry: {
    operation_id: string;
    status: string;
    counterparty?: string;
    invoice_id?: string;
    amount_rub?: number;
    reason?: string;
    evidence_nodes?: string[];
  } | null;
  hitl_proposal?: HITLProposal | null;
  verdict: {
    code: string;
    severity: 'danger' | 'safe' | 'collateral' | 'warning' | 'info';
    label: string;
    detail: string;
  };
  retrieved_nodes: RetrievedNode[];
  retrieved_node_ids: string[];
  used_node_ids: string[];
  mem0_audit: {
    qdrant_active_count: number;
    history_sqlite_deleted_count: number;
  };
  model: string;
  provider: string;
  embedder?: {
    model: string;
    provider: string;
    latency_ms: number;
    live_api: boolean;
  } | null;
  latency_ms: number;
}

export interface BootstrapPayload {
  corpus: {
    nodes: CorpusNode[];
    edges: EdgeRef[];
    tau_work: number;
    tau_wide: number;
    pairwise_e5: Record<string, Record<string, number>>;
  };
  masks: MaskSpec[];
  strategies: StrategySpec[];
  presets: PresetQuery[];
  matrix: MatrixSnapshot;
  initial_state: StateDetail;
  default_target_doc_id: string;
  embedder?: {
    provider: string;
    provider_label: string;
    model: string;
    dims: number;
  };
  mcp_tools?: {
    server: string;
    name: string;
    mode: string;
    description: string;
  }[];
  mode: "live" | "replay";
  providers: string[];
}
