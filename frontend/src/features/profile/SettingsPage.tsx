import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { endpoints } from '../../api/client';
import { useSession } from '../../stores/session';

export function SettingsPage() {
  const { profile, clearSession, theme, toggleTheme } = useSession(); const cache = useQueryClient(); const navigate = useNavigate(); const [confirm, setConfirm] = useState(false); const [busy, setBusy] = useState(false); const [message, setMessage] = useState('');
  const endSession = () => { clearSession(); cache.clear(); navigate('/'); };
  const deleteProfile = async () => {
    if (!profile) return;
    setBusy(true); setMessage('');
    try { await endpoints.deleteProfile(profile.profile_id); clearSession(); cache.clear(); navigate('/'); }
    catch (error) { setMessage(error instanceof Error ? error.message : 'Profile deletion failed.'); }
    finally { setBusy(false); }
  };
  return <div className="stack"><section className="panel"><p className="eyebrow">PREFERENCES</p><h2>Appearance</h2><div className="actions"><span>Current theme: {theme}</span><button className="button secondary" onClick={toggleTheme}>Switch to {theme === 'light' ? 'dark' : 'light'} theme</button></div></section>
    <section className="panel"><p className="eyebrow">PROFILE ACCESS</p><h2>{profile ? 'Anonymous profile' : 'No profile session'}</h2>{profile ? <><p>Display name: {profile.display_name || 'Not set'} · Profile ID: <code>{profile.profile_id}</code></p><p className="small muted">Your access token is held in memory only. Ending the session clears all cached profile data. You will need the original token and profile ID to access the profile again.</p><button className="button secondary" onClick={endSession}>End session and clear private data</button><div className="danger-zone"><h3>Delete profile data</h3><p>Deletion permanently removes this profile and its associated records.</p>{!confirm ? <button className="button danger" onClick={() => setConfirm(true)}>Delete profile…</button> : <div className="actions"><span role="alert">Delete this profile permanently?</span><button className="button danger" onClick={() => void deleteProfile()} disabled={busy}>{busy ? 'Deleting…' : 'Confirm deletion'}</button><button className="button secondary" onClick={() => setConfirm(false)}>Cancel</button></div>}</div>{message && <p className="notice error" role="alert">{message}</p>}</> : <p className="muted">Create a profile to manage profile data.</p>}</section>
  </div>;
}
