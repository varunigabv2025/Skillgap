import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { SettingsPage } from './SettingsPage';
import { useSession } from '../../stores/session';

const api = vi.hoisted(() => ({ deleteProfile: vi.fn() }));
vi.mock('../../api/client', () => ({ endpoints: api }));

function renderSettings(client: QueryClient) {
  return render(<QueryClientProvider client={client}><MemoryRouter><SettingsPage/></MemoryRouter></QueryClientProvider>);
}

describe('profile settings', () => {
  beforeEach(() => {
    localStorage.clear();
    useSession.setState({ profile: { profile_id: 'profile-synthetic-2', display_name: 'Synthetic learner' }, token: 'synthetic-secret', theme: 'light', targetCareer: 'Data Scientist' });
    api.deleteProfile.mockReset();
  });

  it('ends the session and clears profile-scoped query data', () => {
    const client = new QueryClient();
    client.setQueryData(['profile', 'profile-synthetic-2', 'assessment'], { skills: { python: 50 } });
    renderSettings(client);
    fireEvent.click(screen.getByRole('button', { name: /end session and clear private data/i }));
    expect(useSession.getState().profile).toBeNull();
    expect(useSession.getState().token).toBeNull();
    expect(client.getQueryData(['profile', 'profile-synthetic-2', 'assessment'])).toBeUndefined();
  });

  it('requires confirmation and preserves the session if deletion fails', async () => {
    api.deleteProfile.mockRejectedValue(new Error('Network unavailable.'));
    renderSettings(new QueryClient());
    fireEvent.click(screen.getByRole('button', { name: /delete profile/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/delete this profile permanently/i);
    fireEvent.click(screen.getByRole('button', { name: /confirm deletion/i }));
    const deletionError = await screen.findByText('Network unavailable.');
    expect(deletionError).toHaveAttribute('role', 'alert');
    expect(useSession.getState().profile?.profile_id).toBe('profile-synthetic-2');
  });
});
