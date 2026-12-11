import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { AssessmentPage } from '../features/assessment/AssessmentPage';
import { useSession } from '../stores/session';

const saveAssessment = vi.hoisted(() => vi.fn());
vi.mock('../api/client', () => ({ endpoints: { skills: async () => ({ items: ['python'] }), assessment: async () => ({ profile_id: 'p1', skills: { python: null } }), assessmentHistory: async () => ({ items: [] }), saveAssessment } }));

describe('skill assessment', () => {
  beforeEach(() => {
    localStorage.clear();
    useSession.setState({ profile: { profile_id: 'p1', display_name: null }, token: 'in-memory-only', theme: 'light', targetCareer: '' });
    saveAssessment.mockReset();
    saveAssessment.mockImplementation(async (_id: string, scores: Record<string, number | null>) => scores);
  });

  it('keeps unassessed different from a score of zero', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><AssessmentPage/></MemoryRouter></QueryClientProvider>);
    expect(await screen.findByLabelText('python proficiency')).toHaveValue('');
    expect(screen.getByRole('option', { name: '0' })).toBeInTheDocument();
  });

  it('does not persist the profile credential in browser storage', () => {
    const saved = localStorage.getItem('skillgap-preferences') ?? '';
    expect(saved).not.toContain('in-memory-only');
    expect(saved).not.toContain('private-id');
  });

  it('submits zero as a measured score and reports a successful save', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><AssessmentPage/></MemoryRouter></QueryClientProvider>);
    const control = await screen.findByLabelText('python proficiency');
    fireEvent.change(control, { target: { value: '0' } });
    fireEvent.click(screen.getByRole('button', { name: /save assessment/i }));
    await waitFor(() => expect(saveAssessment).toHaveBeenCalledWith('p1', { python: 0 }));
    expect(await screen.findByText(/assessment saved to your profile/i)).toBeInTheDocument();
  });

  it('shows backend failure without reporting a false save success', async () => {
    saveAssessment.mockRejectedValueOnce(new Error('Profile access is required.'));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><AssessmentPage/></MemoryRouter></QueryClientProvider>);
    fireEvent.change(await screen.findByRole('combobox', { name: 'python proficiency' }), { target: { value: '50' } });
    fireEvent.click(screen.getByRole('button', { name: /save assessment/i }));
    expect(await screen.findByText('Profile access is required.')).toBeInTheDocument();
    expect(screen.queryByText(/assessment saved to your profile/i)).not.toBeInTheDocument();
  });
});
