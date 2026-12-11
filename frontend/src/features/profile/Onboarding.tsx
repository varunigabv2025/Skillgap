import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { z } from 'zod';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { endpoints } from '../../api/client';
import { useSession } from '../../stores/session';

const schema = z.object({ displayName: z.string().trim().max(100, 'Use 100 characters or fewer').optional() });
type FormData = z.infer<typeof schema>;
const restoreSchema = z.object({ profileId: z.string().uuid('Enter the profile ID shown in Settings'), accessKey: z.string().min(1, 'Enter your saved access key') });
type RestoreForm = z.infer<typeof restoreSchema>;

export function Onboarding() {
  const [credential, setCredential] = useState(''); const [reveal, setReveal] = useState(false); const [mode, setMode] = useState<'create' | 'restore'>('create'); const [restoreError, setRestoreError] = useState(''); const [restoring, setRestoring] = useState(false);
  const { register, handleSubmit, formState: { errors } } = useForm<FormData>({ resolver: zodResolver(schema) });
  const recoveryForm = useForm<RestoreForm>({ resolver: zodResolver(restoreSchema) });
  const setSession = useSession((s) => s.setSession);
  const navigate = useNavigate(); const cache = useQueryClient();
  const create = useMutation({ mutationFn: (name: string) => endpoints.createProfile(name), onSuccess: (result) => {
    const { access_token, ...profile } = result;
    setSession(profile, access_token); cache.clear(); setCredential(access_token);
  } });
  const submit = handleSubmit((data) => create.mutate(data.displayName ?? ''));
  const restore = recoveryForm.handleSubmit(async (data) => {
    setRestoring(true); setRestoreError('');
    try {
      const restored = await endpoints.restoreProfile(data.profileId, data.accessKey);
      setSession(restored, data.accessKey); cache.clear(); recoveryForm.reset(); navigate('/app/overview');
    } catch (error) { setRestoreError(error instanceof Error ? error.message : 'Profile access could not be restored.'); }
    finally { setRestoring(false); }
  });
  return <main className="onboarding-page"><a className="brand" href="/"><span className="brand-mark">S</span> SkillGap</a>
    <section className="panel onboarding-card"><p className="eyebrow">YOUR PRIVATE LEARNING SPACE</p><h1>Start with your strengths.</h1>
      <p className="muted">Create an anonymous profile to explore real skill assessments, career comparisons, and learning plans. No email required.</p>
      {!create.data && mode === 'create' ? <form className="stack" onSubmit={submit}>
        <label htmlFor="displayName">Display name <span className="muted">(optional)</span></label>
        <input id="displayName" autoComplete="nickname" placeholder="How should we address you?" {...register('displayName')} />
        {errors.displayName && <span className="field-error">{errors.displayName.message}</span>}
        {create.isError && <p className="notice error" role="alert">{create.error.message}</p>}
        <button className="button primary" disabled={create.isPending}>{create.isPending ? 'Creating profile…' : 'Create my profile'}</button>
        <button className="text-button" type="button" onClick={() => setMode('restore')}>Restore a saved profile</button>
      </form> : !create.data && mode === 'restore' ? <form className="stack" onSubmit={restore}>
        <p className="muted">Use the profile ID and access key you saved. They are sent only to the SkillGap API; the key is held in memory after successful verification.</p>
        <label htmlFor="restoreProfileId">Profile ID</label><input id="restoreProfileId" autoComplete="off" {...recoveryForm.register('profileId')} />{recoveryForm.formState.errors.profileId && <span className="field-error">{recoveryForm.formState.errors.profileId.message}</span>}
        <label htmlFor="restoreAccessKey">Profile access key</label><input id="restoreAccessKey" type="password" autoComplete="off" {...recoveryForm.register('accessKey')} />{recoveryForm.formState.errors.accessKey && <span className="field-error">{recoveryForm.formState.errors.accessKey.message}</span>}
        {restoreError && <p className="notice error" role="alert">{restoreError}</p>}
        <button className="button primary" disabled={restoring}>{restoring ? 'Checking access…' : 'Restore profile session'}</button><button className="text-button" type="button" onClick={() => setMode('create')}>Create a new profile</button>
      </form> : <div className="stack">
        <div className="notice success">Profile created. Your access key is shown once; keep it somewhere private to restore access later.</div>
        <label htmlFor="accessKey">Profile access key</label><input id="accessKey" type={reveal ? 'text' : 'password'} autoComplete="new-password" readOnly value={credential} onFocus={(event) => event.currentTarget.select()} />
        <button className="text-button" type="button" onClick={() => setReveal((shown) => !shown)}>{reveal ? 'Hide access key' : 'Show access key'}</button>
        <p className="small muted">The key stays in memory in this browser session. It is not written to local storage, the URL, or logs. Losing it means this profile cannot be recovered.</p>
        <button className="button primary" onClick={() => navigate('/app/assessment')}>Continue to assessment</button>
      </div>}
    </section></main>;
}
