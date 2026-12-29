import type {
  AssistantResponse,
  BatchRecord,
  BatchSummary,
  BootstrapData,
  SkillKey,
  StartRunResponse,
  StepRunResponse,
  VerifyResponse,
} from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error((data as { error?: string }).error || `请求失败 (${res.status})`)
  }
  return data as T
}

export const api = {
  bootstrap: () => request<BootstrapData>('/api/bootstrap'),

  listBatches: () => request<{ batches: BatchSummary[] }>('/api/batches'),

  getBatch: (batchId: string) =>
    request<{ batch: BatchRecord; summary: BatchSummary }>(`/api/batches/${encodeURIComponent(batchId)}`),

  verifyBatch: (batchId: string) =>
    request<VerifyResponse>(`/api/batches/${encodeURIComponent(batchId)}/verify`, { method: 'POST', body: '{}' }),

  reportUrl: (batchId: string) => `/api/batches/${encodeURIComponent(batchId)}/report`,

  openFolder: (target: 'root' | 'legacy' | 'batch', batchId?: string) =>
    request<{ ok: boolean; path: string }>('/api/open-folder', {
      method: 'POST',
      body: JSON.stringify({ target, batch_id: batchId }),
    }),

  startRun: (params: { skills: SkillKey[]; budget: number; seed: number; trials: number }) =>
    request<StartRunResponse>('/api/runs/start', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  stepRun: (runId: string, opts: { count?: number; fast_forward?: boolean } = {}) =>
    request<StepRunResponse>(`/api/runs/${encodeURIComponent(runId)}/step`, {
      method: 'POST',
      body: JSON.stringify(opts),
    }),

  cancelRun: (runId: string) =>
    request<{ cancelled: boolean }>(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
      method: 'POST',
      body: '{}',
    }),

  askAssistant: (payload: {
    text: string
    batch_id?: string | null
    focus?: [string | null, number | null]
    defaults?: { budget: number; trials: number; seed: number }
  }) =>
    request<AssistantResponse>('/api/assistant', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
