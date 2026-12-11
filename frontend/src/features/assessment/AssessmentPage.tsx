import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { endpoints } from '../../api/client';
import { useSession } from '../../stores/session';

const schema = z.object({ scores: z.record(z.string(), z.number().finite().min(0).max(100).nullable()) });
type AssessmentForm = z.infer<typeof schema>;

export function AssessmentPage() {
  const profile = useSession((s) => s.profile); const cache = useQueryClient();
  const skills = useQuery({ queryKey: ['catalog', 'skills'], queryFn: ({ signal }) => endpoints.skills(signal) });
  const assessment = useQuery({ queryKey: ['profile', profile?.profile_id, 'assessment'], queryFn: ({ signal }) => endpoints.assessment(profile!.profile_id, signal), enabled: Boolean(profile) });
  const form = useForm<AssessmentForm>({ resolver: zodResolver(schema), defaultValues: { scores: {} } });
  const { reset } = form;
  useEffect(() => { if (assessment.data) reset({ scores: assessment.data.skills }); }, [assessment.data, reset]);
  const values = { ...(assessment.data?.skills ?? {}), ...(form.watch('scores') ?? {}) };
  const assessed = Object.values(values).filter((score) => score !== null && score !== undefined).length;
  const save = useMutation({ mutationFn: (payload: Record<string, number | null>) => endpoints.saveAssessment(profile!.profile_id, payload), onSuccess: async () => { await cache.invalidateQueries({ queryKey: ['profile', profile?.profile_id] }); } });
  const submit = form.handleSubmit((data) => save.mutate(data.scores));
  if (!profile) return <div className="empty panel"><h2>Create a profile to assess your skills</h2><a className="button primary" href="/start">Get started</a></div>;
  return <div className="stack"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">SELF-REPORTED · EDITABLE ANYTIME</p><h2>How comfortable are you today?</h2><p className="muted">Leave a skill unassessed if you are unsure. Zero is a valid score and is different from unassessed.</p></div><div className="count-pill">{assessed} assessed</div></div>
    {skills.isPending ? <div className="skeleton">Loading supported skills…</div> : skills.isError ? <p className="notice error">{skills.error.message}</p> :
      <form onSubmit={submit}><div className="skill-grid">{skills.data.items.map((skill) => { const value = values[skill]; return <div className="skill-row" key={skill}>
        <div><label htmlFor={`skill-${skill}`}>{skill.replaceAll('_', ' ')}</label><p className="small muted">Choose a score from 0 to 100 or leave unassessed.</p></div>
        <select id={`skill-${skill}`} aria-label={`${skill.replaceAll('_', ' ')} proficiency`} value={value == null ? '' : String(value)} {...form.register(`scores.${skill}`, { setValueAs: (raw: string) => raw === '' ? null : Number(raw) })}>
          <option value="">Unassessed</option>{Array.from({ length: 21 }, (_, i) => i * 5).map((n) => <option key={n} value={n}>{n}</option>)}
        </select></div>; })}</div>
      <div className="actions"><span className="muted small">{skills.data?.items.length ? `${Math.round(assessed / skills.data.items.length * 100)}% complete` : ''}</span><button className="button primary" type="submit" disabled={save.isPending || assessment.isPending || !skills.data}>{save.isPending ? 'Saving…' : 'Save assessment'}</button></div></form>
      }
      {save.isError && <p className="notice error" role="alert">{save.error.message}</p>}{save.isSuccess && <p className="notice success" role="status">Assessment saved to your profile.</p>}
    </section><AssessmentHistory /></div>;
}

function AssessmentHistory() {
  const profile = useSession((s) => s.profile);
  const history = useQuery({ queryKey: ['profile', profile?.profile_id, 'assessment-history'], queryFn: ({ signal }) => endpoints.assessmentHistory(profile!.profile_id, signal), enabled: Boolean(profile) });
  return <section className="panel"><div className="panel-heading"><h2>Assessment history</h2></div>{history.isPending ? <p className="muted">Loading history…</p> : history.isError ? <p className="muted">{history.error.message}</p> : <p className="muted">{Array.isArray((history.data as { items?: unknown[] }).items) ? `${(history.data as { items: unknown[] }).items.length} assessment events recorded.` : 'No assessment events yet.'}</p>}</section>;
}
