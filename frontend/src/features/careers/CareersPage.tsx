import { useQuery } from '@tanstack/react-query';
import { ArrowRight, BriefcaseBusiness } from 'lucide-react';
import { endpoints } from '../../api/client';
import { useSession } from '../../stores/session';
import { JsonPanel } from '../../components/feedback/JsonPanel';

export function CareersPage() {
  const careers = useQuery({ queryKey: ['catalog', 'careers'], queryFn: ({ signal }) => endpoints.careers(signal) });
  const chosen = useSession((s) => s.targetCareer); const choose = useSession((s) => s.setTargetCareer);
  return <div className="stack"><p className="muted">Explore the paths supported by the current career requirements catalog. These are illustrative learning options, not employment predictions.</p>
    {careers.isPending ? <div className="skeleton">Loading supported careers…</div> : careers.isError ? <p className="notice error">{careers.error.message}</p> : <div className="career-grid">{careers.data.items.map((career) => <article className={`panel career-card ${career === chosen ? 'selected' : ''}`} key={career}>
      <span className="metric-icon"><BriefcaseBusiness/></span><h2>{career}</h2><p className="muted">View the backend-authored requirements and compare them with your assessment.</p>
      <button className={`button ${career === chosen ? 'primary' : 'secondary'}`} onClick={() => choose(career)}>{career === chosen ? 'Selected target' : 'Choose this career'} <ArrowRight size={16}/></button>
      {career === chosen && <p className="small muted">Your choice is held in session memory. You can change it any time.</p>}
    </article>)}</div>}{chosen && <JsonPanel title={`${chosen} requirements`} queryKey={['career', chosen, 'requirements']} load={(signal) => endpoints.requirements(chosen, signal)}/>}</div>;
}
