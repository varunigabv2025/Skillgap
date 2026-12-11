import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { Onboarding } from './Onboarding';
import { useSession } from '../../stores/session';

const api = vi.hoisted(() => ({ createProfile: vi.fn(), restoreProfile: vi.fn() }));
vi.mock('../../api/client', () => ({ endpoints: api }));

function renderOnboarding() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter><Onboarding/></MemoryRouter></QueryClientProvider>);
}

describe('profile onboarding', () => {
  beforeEach(() => {
    localStorage.clear();
    useSession.setState({ profile: null, token: null, theme: 'light', targetCareer: '' });
    api.createProfile.mockReset();
    api.restoreProfile.mockReset();
  });

  it('creates a synthetic profile and keeps the returned key out of browser storage', async () => {
    api.createProfile.mockResolvedValue({ profile_id: 'profile-synthetic-1', display_name: 'Test learner', access_token: 'one-time-synthetic-token' });
    renderOnboarding();
    fireEvent.change(screen.getByLabelText(/display name/i), { target: { value: 'Test learner' } });
    fireEvent.click(screen.getByRole('button', { name: /create my profile/i }));
    const key = await screen.findByLabelText('Profile access key');
    expect(key).toHaveValue('one-time-synthetic-token');
    expect(useSession.getState().profile?.profile_id).toBe('profile-synthetic-1');
    const stored = localStorage.getItem('skillgap-preferences') ?? '';
    expect(stored).not.toContain('one-time-synthetic-token');
    expect(stored).not.toContain('profile-synthetic-1');
  });

  it('announces a failed session restoration and does not set a session', async () => {
    api.restoreProfile.mockRejectedValue(new Error('Profile was not found or access was denied.'));
    renderOnboarding();
    fireEvent.click(screen.getByRole('button', { name: /restore a saved profile/i }));
    fireEvent.change(screen.getByLabelText('Profile ID'), { target: { value: '00000000-0000-4000-8000-000000000001' } });
    fireEvent.change(screen.getByLabelText('Profile access key'), { target: { value: 'invalid-synthetic-token' } });
    fireEvent.click(screen.getByRole('button', { name: /restore profile session/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/access was denied/i);
    expect(useSession.getState().profile).toBeNull();
  });

  it('rejects an invalid restore form before making a network request', async () => {
    renderOnboarding();
    fireEvent.click(screen.getByRole('button', { name: /restore a saved profile/i }));
    fireEvent.change(screen.getByLabelText('Profile ID'), { target: { value: 'not-a-profile-id' } });
    fireEvent.click(screen.getByRole('button', { name: /restore profile session/i }));
    await waitFor(() => expect(api.restoreProfile).not.toHaveBeenCalled());
    expect(await screen.findByText(/enter the profile id shown in settings/i)).toBeInTheDocument();
  });
});
