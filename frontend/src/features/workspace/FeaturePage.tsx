import { useState } from 'react';
import { ChartNoAxesCombined, ClipboardCheck, Target } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { endpoints } from '../../api/client';
import { useSession } from '../../stores/session';
import { JsonPanel } from '../../components/feedback/JsonPanel';
import { RoadmapGraph } from './RoadmapGraph';
import { SkillGapChart, type SkillGapRow } from '../../components/charts/SkillGapChart';

type Feature = 'gap' | 'recommendations' | 'roadmap' | 'progress' | 'explainability';
export function FeaturePage({ feature }: { feature: Feature }) {
  const profile = useSession((s) => s.profile); const career = useSession((s) => s.targetCareer); const cache = useQueryClient();
  const [weeklyHours, setWeeklyHours] = useState(6); const [roadmapId, setRoadmapId] = useState(''); const [targetSkill, setTargetSkill] = useState(''); const [score, setScore] = useState(50);
  const careers = useQuery({ queryKey: ['catalog', 'careers'], queryFn: ({ signal }) => endpoints.careers(signal) });
  const [selectedCareer, setSelectedCareer] = useState(''); const selected = selectedCareer || career;
  const gap = useMutation({ mutationFn: () => endpoints.gap(profile!.profile_id, selected) });
  const recs = useMutation({ mutationFn: () => endpoints.recommendations(profile!.profile_id, selected) });
  const makeRoadmap = useMutation({ mutationFn: () => endpoints.roadmap(profile!.profile_id, selected, weeklyHours), onSuccess: async (result) => {
    const id = (result as { roadmap_id?: string }).roadmap_id; if (id) setRoadmapId(id); await cache.invalidateQueries({ queryKey: ['profile', profile?.profile_id, 'roadmaps'] });
  } });
  const roadmapList = useQuery({ queryKey: ['profile', profile?.profile_id, 'roadmaps'], queryFn: ({ signal }) => endpoints.roadmaps(profile!.profile_id, signal), enabled: Boolean(profile && ['roadmap', 'progress'].includes(feature)) });
  const reassess = useMutation({ mutationFn: () => endpoints.reassess(activeRoadmap, targetSkill, score), onSuccess: () => cache.invalidateQueries({ queryKey: ['roadmap', activeRoadmap] }) });
  const revise = useMutation({ mutationFn: () => endpoints.revise(activeRoadmap, targetSkill, score), onSuccess: async () => { await cache.invalidateQueries({ queryKey: ['roadmap', activeRoadmap] }); await cache.invalidateQueries({ queryKey: ['profile', profile?.profile_id, 'roadmaps'] }); } });
  const roadmaps = (roadmapList.data as { items?: { roadmap_id: string; target_career?: string }[] } | undefined)?.items ?? [];
  const activeRoadmap = roadmapId || roadmaps[0]?.roadmap_id || '';
  const local = useMutation({ mutationFn: () => endpoints.predictionExplanation(profile!.profile_id) });
  const sensitivity = useMutation({ mutationFn: () => endpoints.sensitivity(profile!.profile_id) });
  const counter = useMutation({ mutationFn: () => endpoints.counterfactual(profile!.profile_id, selected) });
  if (!profile && ['gap', 'recommendations', 'roadmap', 'progress'].includes(feature)) return <div className="empty panel"><h2>A profile is needed for this view</h2><p className="muted">Create a private profile to save results and access profile-scoped features.</p><a className="button primary" href="/start">Create profile</a></div>;
  const picker = <div className="actions"><label htmlFor="career-picker">Target career</label><select id="career-picker" value={selected} onChange={(e) => setSelectedCareer(e.target.value)}><option value="">Choose a career</option>{careers.data?.items.map((c) => <option key={c}>{c}</option>)}</select></div>;
  if (feature === 'gap') return <div className="stack"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">RULE-BASED ANALYSIS</p><h2>Understand the requirements</h2></div></div><p className="muted">Coverage, assessment completeness, and priority gaps are reported separately by the backend.</p>{picker}<button className="button primary" disabled={!selected || gap.isPending} onClick={() => gap.mutate()}>Analyze selected career</button>{gap.isError && <p className="notice error">{gap.error.message}</p>}{gap.data !== undefined && <><CoverageCards data={gap.data}/><SkillGapChart rows={((gap.data as { skill_analysis?: SkillGapRow[] }).skill_analysis ?? [])}/><pre className="json-data">{JSON.stringify(gap.data, null, 2)}</pre></>}</section></div>;
  if (feature === 'recommendations') return <div className="stack"><section className="panel"><p className="eyebrow">BACKEND CATALOG</p><h2>Resources and practical projects</h2><p className="muted">Recommendation ranking stays in the existing engine. External resource links open with safe link attributes.</p>{picker}<button className="button primary" disabled={!selected || recs.isPending} onClick={() => recs.mutate()}>Get recommendations</button>{recs.isError && <p className="notice error">{recs.error.message}</p>}{recs.data !== undefined && <RecommendationCards result={recs.data}/>}</section></div>;
  if (feature === 'roadmap') return <div className="stack"><section className="panel"><p className="eyebrow">PREREQUISITE-AWARE PLAN</p><h2>Build a learning roadmap</h2>{picker}<label htmlFor="weekly-hours">Available hours per week</label><input id="weekly-hours" type="number" min="1" max="80" value={weeklyHours} onChange={(e) => setWeeklyHours(Number(e.target.value))}/><button className="button primary" disabled={!selected || makeRoadmap.isPending} onClick={() => makeRoadmap.mutate()}>Generate roadmap</button>{makeRoadmap.isError && <p className="notice error">{makeRoadmap.error.message}</p>}</section>
    {activeRoadmap && <><RoadmapSummary id={activeRoadmap}/><JsonPanel title="Weekly schedule" queryKey={['roadmap', activeRoadmap, 'schedule']} load={(signal) => endpoints.schedule(activeRoadmap, signal)}/></>}</div>;
  if (feature === 'progress') return <div className="stack"><section className="panel"><p className="eyebrow">YOUR ROADMAPS</p><h2>Progress tracker</h2>{roadmapList.isPending ? <p>Loading saved roadmaps…</p> : roadmapList.isError ? <p className="notice error">{roadmapList.error.message}</p> : <select aria-label="Choose roadmap" value={activeRoadmap} onChange={(e) => setRoadmapId(e.target.value)}><option value="">Select a roadmap</option>{roadmaps.map((r) => <option key={r.roadmap_id} value={r.roadmap_id}>{r.target_career ?? r.roadmap_id}</option>)}</select>}{!activeRoadmap && !roadmapList.isPending && <Link to="/app/roadmap">Create a roadmap</Link>}</section>{activeRoadmap && <><JsonPanel title="Roadmap progress" queryKey={['roadmap', activeRoadmap, 'progress']} load={(signal) => endpoints.progress(activeRoadmap, signal)}/><JsonPanel title="Progress history" queryKey={['roadmap', activeRoadmap, 'progress-history']} load={(signal) => endpoints.progressHistory(activeRoadmap, signal)}/>
    <section className="panel"><h2>Record a reassessment</h2><p className="muted small">A score records a self-reported update; it does not prove mastery.</p><div className="actions"><input aria-label="Skill identifier" placeholder="e.g. python" value={targetSkill} onChange={(e) => setTargetSkill(e.target.value)}/><input aria-label="New proficiency" type="number" min="0" max="100" value={score} onChange={(e) => setScore(Number(e.target.value))}/><button className="button secondary" onClick={() => reassess.mutate()} disabled={!targetSkill || reassess.isPending}>Save reassessment</button><button className="button primary" onClick={() => revise.mutate()} disabled={!targetSkill || revise.isPending}>Adapt roadmap</button></div>{reassess.isError && <p className="notice error">{reassess.error.message}</p>}{revise.isError && <p className="notice error">{revise.error.message}</p>}{revise.isSuccess && <p className="notice success">Roadmap revised using the backend planner.</p>}</section></>}</div>;
  return <div className="stack"><section className="panel"><p className="eyebrow">TRANSPARENT MODEL INFORMATION</p><h2>Inspect the model, its limits, and this profile’s explanation</h2><p className="muted">Explanations run only when requested. The service reports its supported SHAP or deterministic fallback method.</p></section>
    <JsonPanel title="Model and explanation capability" queryKey={['explainability', 'model']} load={(signal) => endpoints.model(signal)}/><JsonPanel title="Held-out synthetic evaluation" queryKey={['explainability', 'reliability']} load={(signal) => endpoints.reliability(signal)}/><JsonPanel title="Global feature importance" queryKey={['explainability', 'global']} load={(signal) => endpoints.globalExplanation(signal)}/>
    {profile && <section className="panel"><h2>Profile explanation tools</h2><div className="actions"><button className="button secondary" onClick={() => local.mutate()} disabled={local.isPending}>Explain prediction</button><button className="button secondary" onClick={() => sensitivity.mutate()} disabled={sensitivity.isPending}>Check sensitivity</button>{picker}<button className="button primary" onClick={() => counter.mutate()} disabled={!selected || counter.isPending}>Explore counterfactual</button></div>{[local, sensitivity, counter].map((mutation, i) => mutation.data ? <pre className="json-data" key={i}>{JSON.stringify(mutation.data, null, 2)}</pre> : mutation.isError ? <p className="notice error" key={i}>{mutation.error.message}</p> : null)}</section>}
  </div>;
}

function RoadmapSummary({ id }: { id: string }) {
  const roadmap = useQuery({ queryKey: ['roadmap', id], queryFn: ({ signal }) => endpoints.roadmapById(id, signal) });
  const cache = useQueryClient();
  const update = useMutation({ mutationFn: ({ taskId, status }: { taskId: string; status: string }) => endpoints.updateTask(id, taskId, status), onSuccess: async () => { await cache.invalidateQueries({ queryKey: ['roadmap', id] }); await cache.invalidateQueries({ queryKey: ['roadmap', id, 'progress'] }); await cache.invalidateQueries({ queryKey: ['roadmap', id, 'progress-history'] }); } });
  if (roadmap.isPending) return <div className="panel skeleton">Loading roadmap…</div>;
  if (roadmap.isError) return <div className="panel notice error">{roadmap.error.message}</div>;
  const result = roadmap.data as { tasks?: Record<string, unknown>[]; roadmap_id?: string };
  return <><section className="panel"><div className="panel-heading"><div><p className="eyebrow">ROADMAP GRAPH</p><h2>Prerequisite sequence</h2></div><span className="muted small">{result.tasks?.length ?? 0} tasks</span></div><p className="muted">The graph uses prerequisite identifiers returned by the roadmap API. A list view follows for keyboard and screen reader access.</p><RoadmapGraph tasks={result.tasks ?? []} onUpdate={(taskId, status) => update.mutate({ taskId, status })}/>{update.isError && <p className="notice error">{update.error.message} Check prerequisites and the latest assessment before completing a task.</p>}{update.isSuccess && <p className="notice success">Task status saved.</p>}</section><JsonPanel title="Persisted roadmap detail" queryKey={['roadmap', id]} load={(signal) => endpoints.roadmapById(id, signal)}/></>;
}

function CoverageCards({ data }: { data: unknown }) {
  const value = data as { target_career?: string; overall_skill_coverage?: { value_pct: number | null; status: string }; assessment_completeness?: { completeness_pct: number; assessed_skill_count: number; applicable_skill_count: number; unassessed_skill_count: number }; priority_categories?: Record<string, string[]> };
  const coverage = value.overall_skill_coverage;
  const completion = value.assessment_completeness;
  return <div className="metric-grid"><article className="metric-card"><div className="metric-icon"><ChartNoAxesCombined aria-hidden="true"/></div><p className="muted small">Weighted skill coverage</p><strong>{coverage?.value_pct == null ? 'Unavailable' : `${coverage.value_pct.toFixed(1)}%`}</strong><p className="muted small">{coverage?.status ?? 'No result'}</p></article><article className="metric-card"><div className="metric-icon"><ClipboardCheck aria-hidden="true"/></div><p className="muted small">Assessment completeness</p><strong>{completion ? `${completion.completeness_pct.toFixed(1)}%` : '—'}</strong><p className="muted small">{completion ? `${completion.assessed_skill_count} of ${completion.applicable_skill_count} applicable assessed · ${completion.unassessed_skill_count} unknown` : 'No result'}</p></article><article className="metric-card"><div className="metric-icon"><Target aria-hidden="true"/></div><p className="muted small">High priority gaps</p><strong>{value.priority_categories?.high_priority?.length ?? '—'}</strong><p className="muted small">For {value.target_career ?? 'selected career'}</p></article></div>;
}

function RecommendationCards({ result }: { result: unknown }) {
  const payload = result as { resources?: Record<string, unknown>[]; projects?: Record<string, unknown>[]; limitations?: string[] };
  const cards = [...(payload.resources ?? []), ...(payload.projects ?? [])];
  return <div className="stack recommendation-list" aria-live="polite">{cards.length ? cards.map((card, index) => {
    const title = String(card.title ?? 'Recommended learning activity'); const url = safeHttpsUrl(card.url);
    return <article className="recommendation-card" key={String(card.recommendation_id ?? index)}><div><span className="count-pill">{String(card.recommendation_type ?? 'recommendation')}</span><h3>{title}</h3><p className="muted">{String(card.description ?? card.explanation ?? 'Backend-ranked using the selected career and assessed skill profile.')}</p><p className="small muted">{Array.isArray(card.relevant_skills) ? card.relevant_skills.map(String).join(', ') : ''}{typeof card.estimated_hours === 'number' ? ` · ${card.estimated_hours} hours` : ''}{card.difficulty ? ` · ${String(card.difficulty)}` : ''}</p></div>{url && <a href={url} target="_blank" rel="noopener noreferrer" className="text-button">Open resource ↗</a>}</article>;
  }) : <p className="empty muted">The backend returned no recommendations for the current assessment.</p>}{payload.limitations?.map((limitation) => <p className="small muted" key={limitation}>{limitation}</p>)}</div>;
}

function safeHttpsUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  try { const parsed = new URL(value); return parsed.protocol === 'https:' ? parsed.href : null; } catch { return null; }
}
