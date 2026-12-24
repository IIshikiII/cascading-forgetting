import type { BootstrapPayload, ChatResponse, HITLProposal, MatrixSnapshot, StateDetail } from './types';

const BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${body || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  bootstrap: () => request<BootstrapPayload>('/bootstrap'),

  getState: (stateId: string) =>
    request<StateDetail>(`/states/${encodeURIComponent(stateId)}`),

  revoke: (payload: {
    target_doc_id: string;
    mask_id: string;
    strategy: string;
    custom_tau?: number | null;
  }) =>
    request<{
      state: StateDetail;
      created_new: boolean;
      is_precomputed: boolean;
      matrix: MatrixSnapshot;
    }>('/revoke', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  previewThreshold: (target_doc_id: string, tau: number) =>
    request<{
      target_doc_id: string;
      tau: number;
      hits: { id: string; score: number }[];
      hit_ids: string[];
      count: number;
    }>('/preview-threshold', {
      method: 'POST',
      body: JSON.stringify({ target_doc_id, tau }),
    }),

  chat: (payload: {
    state_id: string;
    message: string;
    preset_id?: string | null;
    provider?: string;
    top_k?: number;
  }) =>
    request<ChatResponse>('/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  resetCustom: () =>
    request<{ ok: boolean; matrix: MatrixSnapshot }>('/reset-custom', {
      method: 'POST',
    }),

  resetAll: () =>
    request<{ ok: boolean; initial_state: StateDetail; matrix: MatrixSnapshot }>('/reset-all', {
      method: 'POST',
    }),

  hitlApprove: (payload: {
    proposal_id: string;
    target_doc_id: string;
    mask_id: string;
    strategy: string;
    custom_tau?: number | null;
  }) =>
    request<{
      proposal: HITLProposal;
      state: StateDetail;
      created_new: boolean;
      is_precomputed: boolean;
      matrix: MatrixSnapshot;
    }>('/mcp/hitl/approve', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  hitlReject: (payload: { proposal_id: string; comment?: string }) =>
    request<{ proposal: HITLProposal }>('/mcp/hitl/reject', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
