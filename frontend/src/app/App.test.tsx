import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { AssessmentPage } from '../features/assessment/AssessmentPage';
import { useSession } from '../stores/session';

vi.mock('../api/client', () => ({ endpoints: { skills: async () => ({ items: ['python'] }), assessment: async () => ({ profile_id: 'p1', skills: { python: null } }), assessmentHistory: async () => ({ items: [] }), saveAssessment: async (_id: string, scores: Record<string, number | null>) => scores } }));

describe('skill assessment', () => {
  it('keeps unassessed different from a score of zero', async () => {
    useSession.setState({ profile: { profile_id: 'p1', display_name: null }, token: 'in-memory-only' });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><AssessmentPage/></MemoryRouter></QueryClientProvider>);
    expect(await screen.findByLabelText('python proficiency')).toHaveValue('');
    expect(screen.getByRole('option', { name: '0' })).toBeInTheDocument();
  });

  it('does not persist the profile credential in browser storage', () => {
    useSession.setState({ profile: { profile_id: 'private-id', display_name: null }, token: 'in-memory-only' });
    const saved = localStorage.getItem('skillgap-preferences') ?? '';
    expect(saved).not.toContain('in-memory-only');
    expect(saved).not.toContain('private-id');
  });
});
