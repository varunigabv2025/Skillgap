import { AlertCircle, LoaderCircle, RefreshCw } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';

export function JsonPanel({ title, queryKey, load }: { title: string; queryKey: unknown[]; load: (signal?: AbortSignal) => Promise<unknown> }) {
  const query = useQuery({ queryKey, queryFn: ({ signal }) => load(signal), staleTime: 30_000, retry: 1 });
  return <section className="panel data-panel" aria-live="polite">
    <div className="panel-heading"><div><p className="eyebrow">LIVE API DATA</p><h2>{title}</h2></div>
      {query.isFetching && <LoaderCircle className="spin" aria-label="Loading" size={18} />}</div>
    {query.isPending ? <div className="skeleton" role="status">Loading from SkillGap API…</div> : query.isError ?
      <div className="notice error" role="alert"><AlertCircle size={18} /><span>{query.error instanceof Error ? query.error.message : 'The request failed.'}</span><button className="text-button" onClick={() => void query.refetch()}><RefreshCw size={15} /> Retry</button></div> :
      <pre className="json-data" tabIndex={0}>{JSON.stringify(query.data, null, 2)}</pre>}
  </section>;
}
