import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { JsonPanel } from './JsonPanel';

function mount(load: (signal?: AbortSignal) => Promise<unknown>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } });
  return render(<QueryClientProvider client={client}><JsonPanel title="Synthetic result" queryKey={['quality-panel']} load={load}/></QueryClientProvider>);
}

describe('API data panel states', () => {
  it('renders a successful API payload', async () => {
    mount(async () => ({ status: 'available', score: 0 }));
    expect(await screen.findByText(/"score": 0/)).toBeInTheDocument();
    expect(screen.getByText(/"score": 0/).closest('pre')).toHaveAttribute('tabindex', '0');
  });

  it('shows an error and retries after a failed request', async () => {
    const load = vi.fn().mockRejectedValue(new Error('Backend unavailable.'));
    mount(load);
    expect(await screen.findByRole('alert')).toHaveTextContent('Backend unavailable.');
    load.mockResolvedValue({ status: 'recovered' });
    fireEvent.click(screen.getByRole('button', { name: /retry/i }));
    await waitFor(() => expect(load).toHaveBeenCalledTimes(3));
    expect(await screen.findByText(/recovered/)).toBeInTheDocument();
  });
});
