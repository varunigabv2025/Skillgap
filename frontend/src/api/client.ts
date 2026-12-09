import type { ApiProblem } from '../types/api';
import type { paths } from '../types/openapi.generated';
import { useSession } from '../stores/session';

export type OpenApiOperationPath = keyof paths;

const baseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? '';

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly code: string, message: string) { super(message); this.name = 'ApiError'; }
}

export async function api<T>(path: string, init: RequestInit = {}, auth = false): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(new DOMException('Request timed out', 'TimeoutError')), 15_000);
  const session = useSession.getState();
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  if (auth && session.token) headers.set('X-Profile-Token', session.token);
  try {
    const signal = init.signal ? AbortSignal.any([init.signal, controller.signal]) : controller.signal;
    const response = await fetch(`${baseUrl}${path}`, { ...init, headers, signal, credentials: 'omit' });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({})) as ApiProblem;
      const issue = payload.error;
      const message = issue?.message ?? (response.status === 401 ? 'Profile access is required. Start or restore a profile session.' : `Request failed (${response.status}).`);
      throw new ApiError(response.status, issue?.code ?? 'request_failed', message);
    }
    if (response.status === 204) return undefined as T;
    return await response.json() as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', 'The SkillGap API could not be reached. Check backend readiness and try again.');
  } finally { window.clearTimeout(timeout); }
}

export const endpoints = {
  health: (signal?: AbortSignal) => api<{ status: string }>('/ready', { signal }),
  careers: (signal?: AbortSignal) => api<{ items: string[] }>('/api/v1/careers', { signal }),
  career: (career: string, signal?: AbortSignal) => api(`/api/v1/careers/${encodeURIComponent(career)}`, { signal }),
  requirements: (career: string, signal?: AbortSignal) => api(`/api/v1/careers/${encodeURIComponent(career)}/requirements`, { signal }),
  skills: (signal?: AbortSignal) => api<{ items: string[] }>('/api/v1/skills', { signal }),
  createProfile: (display_name: string) => api<{ profile_id: string; display_name: string | null; access_token: string; created_at: string }>('/api/v1/profiles', { method: 'POST', body: JSON.stringify({ display_name: display_name || null }) }),
  restoreProfile: (id: string, token: string) => api<{ profile_id: string; display_name: string | null; created_at?: string; updated_at?: string }>(`/api/v1/profiles/${encodeURIComponent(id)}`, { headers: { 'X-Profile-Token': token } }),
  profile: (id: string, signal?: AbortSignal) => api(`/api/v1/profiles/${encodeURIComponent(id)}`, { signal }, true),
  updateProfile: (id: string, display_name: string) => api(`/api/v1/profiles/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify({ display_name }) }, true),
  deleteProfile: (id: string) => api<void>(`/api/v1/profiles/${encodeURIComponent(id)}`, { method: 'DELETE' }, true),
  assessment: (id: string, signal?: AbortSignal) => api<{ profile_id: string; skills: Record<string, number | null>; assessed_skill_count?: number }>(`/api/v1/profiles/${encodeURIComponent(id)}/assessments`, { signal }, true),
  saveAssessment: (id: string, skills: Record<string, number | null>) => api(`/api/v1/profiles/${encodeURIComponent(id)}/assessments`, { method: 'PUT', body: JSON.stringify({ skills }) }, true),
  assessmentHistory: (id: string, signal?: AbortSignal) => api(`/api/v1/profiles/${encodeURIComponent(id)}/assessment-history`, { signal }, true),
  prediction: (id: string) => api('/api/v1/predictions', { method: 'POST', body: JSON.stringify({ profile_id: id }) }, true),
  compare: (id: string) => api('/api/v1/skill-gap/compare', { method: 'POST', body: JSON.stringify({ profile_id: id }) }, true),
  gap: (id: string, career: string) => api('/api/v1/skill-gap/analyze', { method: 'POST', body: JSON.stringify({ profile_id: id, career }) }, true),
  recommendations: (id: string, career: string) => api('/api/v1/recommendations/combined', { method: 'POST', body: JSON.stringify({ profile_id: id, career, top_k: 5 }) }, true),
  roadmap: (id: string, career: string, weekly_hours: number) => api('/api/v1/roadmaps', { method: 'POST', body: JSON.stringify({ profile_id: id, career, weekly_hours }) }, true),
  roadmaps: (id: string, signal?: AbortSignal) => api(`/api/v1/profiles/${encodeURIComponent(id)}/roadmaps`, { signal }, true),
  roadmapById: (id: string, signal?: AbortSignal) => api(`/api/v1/roadmaps/${encodeURIComponent(id)}`, { signal }, true),
  roadmapTasks: (id: string, signal?: AbortSignal) => api(`/api/v1/roadmaps/${encodeURIComponent(id)}/tasks`, { signal }, true),
  updateTask: (roadmap: string, task: string, status: string) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/tasks/${encodeURIComponent(task)}`, { method: 'PATCH', body: JSON.stringify({ status }) }, true),
  schedule: (roadmap: string, signal?: AbortSignal) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/schedule`, { signal }, true),
  nextTasks: (roadmap: string, signal?: AbortSignal) => api<{ items: { task_id: string; title: string; skill_id: string; status: string }[] }>(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/next-tasks`, { signal }, true),
  progress: (roadmap: string, signal?: AbortSignal) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/progress`, { signal }, true),
  progressHistory: (roadmap: string, signal?: AbortSignal) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/progress-history`, { signal }, true),
  reassess: (roadmap: string, skill_id: string, proficiency: number) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/reassessments`, { method: 'POST', body: JSON.stringify({ skill_id, proficiency }) }, true),
  revise: (roadmap: string, skill_id: string, proficiency: number) => api(`/api/v1/roadmaps/${encodeURIComponent(roadmap)}/revise`, { method: 'POST', body: JSON.stringify({ skill_id, proficiency }) }, true),
  model: (signal?: AbortSignal) => api('/api/v1/explainability/model', { signal }),
  globalExplanation: (signal?: AbortSignal) => api('/api/v1/explainability/global', { signal }),
  reliability: (signal?: AbortSignal) => api('/api/v1/explainability/reliability', { signal }),
  predictionExplanation: (id: string) => api('/api/v1/explainability/prediction', { method: 'POST', body: JSON.stringify({ profile_id: id }) }, true),
  sensitivity: (id: string) => api('/api/v1/explainability/sensitivity', { method: 'POST', body: JSON.stringify({ profile_id: id }) }, true),
  counterfactual: (id: string, target_career: string) => api('/api/v1/explainability/counterfactual', { method: 'POST', body: JSON.stringify({ profile_id: id, target_career }) }, true),
};
