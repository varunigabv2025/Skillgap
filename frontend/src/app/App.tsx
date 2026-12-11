import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import { createBrowserRouter, Link, NavLink, Outlet, RouterProvider, useLocation } from 'react-router-dom';
import { Activity, AlertCircle, BrainCircuit, BriefcaseBusiness, ChartNoAxesCombined, CheckCircle2, ChevronLeft, ChevronRight, Compass, LayoutDashboard, Menu, Moon, Route, Settings, ShieldCheck, Sparkles, Sun, Target, X } from 'lucide-react';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { MotionConfig, motion } from 'motion/react';
import { useSession } from '../stores/session';
import { endpoints } from '../api/client';
import { Onboarding } from '../features/profile/Onboarding';
import { SettingsPage } from '../features/profile/SettingsPage';

const Dashboard = lazy(() => import('../features/dashboard/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const Assessment = lazy(() => import('../features/assessment/AssessmentPage').then((m) => ({ default: m.AssessmentPage })));
const Careers = lazy(() => import('../features/careers/CareersPage').then((m) => ({ default: m.CareersPage })));
const Features = lazy(() => import('../features/workspace/FeaturePage').then((m) => ({ default: m.FeaturePage })));

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: 1 }, mutations: { retry: 0 } } });
const nav = [
  { to: '/app/overview', label: 'Overview', icon: LayoutDashboard }, { to: '/app/assessment', label: 'Skill assessment', icon: Target },
  { to: '/app/careers', label: 'Career explorer', icon: Compass }, { to: '/app/gap', label: 'Skill gap analysis', icon: ChartNoAxesCombined },
  { to: '/app/recommendations', label: 'Recommendations', icon: Sparkles }, { to: '/app/roadmap', label: 'Learning roadmap', icon: Route },
  { to: '/app/progress', label: 'Progress tracker', icon: Activity }, { to: '/app/explainability', label: 'Explainable AI', icon: BrainCircuit },
];
const labels: Record<string, string> = { '/app/overview': 'Overview', '/app/assessment': 'Skill assessment', '/app/careers': 'Career explorer', '/app/gap': 'Skill gap analysis', '/app/recommendations': 'Recommendations', '/app/roadmap': 'Learning roadmap', '/app/progress': 'Progress tracker', '/app/explainability': 'Explainable AI', '/app/settings': 'Settings' };

class RouteErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <div className="panel error-boundary" role="alert"><h2>This page could not be displayed</h2><p>Reload the page to try again.</p><button className="button secondary" onClick={() => this.setState({ failed: false })}>Try again</button></div> : this.props.children; }
}

function Landing() {
  const careers = ['Machine Learning Engineer', 'Data Scientist', 'Backend Developer', 'Data Engineer'];
  return <main className="landing"><header className="landing-nav"><Brand/><nav><a href="#capabilities">Capabilities</a><a href="#approach">How it works</a><Link className="button secondary" to="/app/overview">Open workspace</Link></nav></header>
    <motion.section className="hero" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .35 }}><div className="hero-copy"><span className="eyebrow"><span className="live-dot"/> A thoughtful way to plan what’s next</span><h1>Make your next<br/><em>skill step</em> clearer.</h1><p>Explore career paths, understand where you want to grow, and turn a personal skill assessment into practical learning steps.</p><div className="actions"><Link className="button primary" to="/start">Create a private profile <ChevronRight size={17}/></Link><a className="text-button" href="#capabilities">Explore the engine <ChevronRight size={16}/></a></div><div className="privacy-note"><ShieldCheck size={17}/> Anonymous profiles · No email required · Self-reported skills stay yours</div></div>
      <div className="preview-card" aria-label="Illustrative product preview"><div className="preview-top"><span className="brand-mark">S</span><div><b>Learning snapshot</b><small>Illustrative interface preview</small></div><span className="status-chip">Sample</span></div><div className="preview-track"><span>Career exploration · illustrative bars</span><div className="preview-graph" aria-hidden="true"><i/><i/><i/><i/></div></div><div className="preview-bottom"><span><b>Explore</b><small>career paths</small></span><span><b>Assess</b><small>skill profile</small></span><span><b>Plan</b><small>learning steps</small></span></div><p className="small muted">Illustration only; your results come from the live API.</p></div>
    </motion.section>
    <section id="capabilities" className="landing-section"><p className="eyebrow">ONE ENGINE, CLEARER CHOICES</p><h2>Make room for exploration.</h2><div className="feature-grid">{[['01','Career profiles','Explore an ML-generated career profile trained on synthetic examples.'],['02','Skill gap analysis','Compare self-reported strengths with illustrative career requirements.'],['03','Practical next steps','Get resources, project ideas, and prerequisite-aware roadmaps.'],['04','Understand the why','Inspect global feature importance and on-demand profile explanations.']].map(([number,title,body]) => <article className="feature-tile" key={number}><span>{number}</span><h3>{title}</h3><p>{body}</p></article>)}</div></section>
    <section id="approach" className="split-section"><div><p className="eyebrow">BUILT TO BE QUESTIONED</p><h2>Guidance with context, not promises.</h2><p>Predictions describe similarity to synthetic career profiles. Requirement thresholds and learning estimates are illustrative. They do not define ability, employability, or your future.</p><p>Choose any supported path yourself, review each explanation, and change your direction whenever you like.</p></div><div className="career-chips">{careers.map((c) => <span key={c}><BriefcaseBusiness size={16}/>{c}</span>)}</div></section>
    <section className="cta-band"><div><p className="eyebrow">START WITH WHAT YOU KNOW</p><h2>Your path is yours to choose.</h2></div><Link className="button primary" to="/start">Get started <ChevronRight size={17}/></Link></section><footer>SkillGap Intelligence Engine <span>Educational exploration · Synthetic model data</span></footer>
  </main>;
}
function Brand() { return <Link to="/" className="brand"><span className="brand-mark"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M8 24V8l8 8 8-8v16"/></svg></span><span>SkillGap<small>INTELLIGENCE ENGINE</small></span></Link>; }
function Shell() {
  const [collapsed, setCollapsed] = useState(false); const [mobileOpen, setMobileOpen] = useState(false); const { profile, theme, toggleTheme } = useSession(); const location = useLocation();
  const mobileMenuButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!mobileOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setMobileOpen(false);
      mobileMenuButton.current?.focus();
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [mobileOpen]);
  const page = labels[location.pathname] ?? 'Workspace';
  return <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''} ${mobileOpen ? 'mobile-open' : ''}`} data-theme={theme}>
    {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)}/>}
    <aside className="sidebar"><div className="sidebar-brand"><Brand/><button className="icon-button collapse-btn" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => setCollapsed(!collapsed)}>{collapsed ? <ChevronRight/> : <ChevronLeft/>}</button><button className="icon-button mobile-close" aria-label="Close menu" onClick={() => setMobileOpen(false)}><X/></button></div><p className="nav-caption">YOUR WORKSPACE</p><nav aria-label="Main navigation">{nav.map(({to,label,icon:Icon}) => <NavLink key={to} to={to} onClick={() => setMobileOpen(false)} title={collapsed ? label : undefined}><Icon size={18}/><span>{label}</span></NavLink>)}</nav><div className="sidebar-bottom"><NavLink to="/app/settings" onClick={() => setMobileOpen(false)}><Settings size={18}/><span>Settings</span></NavLink><div className="profile-mini"><span className="avatar">{profile?.display_name?.[0]?.toUpperCase() ?? 'S'}</span><span><b>{profile?.display_name || 'Guest session'}</b><small>{profile ? 'Private profile' : 'No profile connected'}</small></span></div></div></aside>
    <div className="main-column"><header className="topbar"><button ref={mobileMenuButton} className="icon-button mobile-menu" aria-label="Open navigation" aria-expanded={mobileOpen} onClick={() => setMobileOpen(true)}><Menu/></button><div className="breadcrumbs"><Link to="/">Home</Link><ChevronRight size={14}/><span>{page}</span></div><div className="top-actions"><ApiStatus/><button className="icon-button" aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`} onClick={toggleTheme}>{theme === 'light' ? <Moon size={18}/> : <Sun size={18}/>}</button><Link className="avatar" to="/app/settings" aria-label="Profile settings">{profile?.display_name?.[0]?.toUpperCase() ?? 'S'}</Link></div></header>
      <main className="content"><div className="page-title"><div><p className="eyebrow">SKILLGAP WORKSPACE</p><h1>{page}</h1></div>{profile && <span className="profile-badge">{profile.display_name || 'Anonymous profile'}</span>}</div><RouteErrorBoundary><Suspense fallback={<div className="panel skeleton" role="status">Loading workspace…</div>}><Outlet/></Suspense></RouteErrorBoundary></main><footer className="app-footer">SkillGap Intelligence Engine <span>Guidance based on illustrative data</span></footer></div>
  </div>;
}
function ApiStatus() {
  const query = useQuery({ queryKey: ['backend', 'readiness'], queryFn: ({ signal }) => endpoints.health(signal), refetchInterval: 30_000, retry: false });
  if (query.isPending) return <div className="api-status" role="status">Checking API…</div>;
  return <div className={`api-status ${query.isError ? 'api-down' : ''}`} role="status" aria-live="polite">{query.isError ? <AlertCircle size={14}/> : <CheckCircle2 size={14}/>} {query.isError ? 'API unavailable' : 'API ready'}</div>;
}
function NotFound() { return <main className="not-found"><Brand/><h1>Page not found</h1><Link to="/app/overview">Return to your workspace</Link></main>; }
const router = createBrowserRouter([
  { path: '/', element: <Landing/> }, { path: '/start', element: <Onboarding/> },
  { path: '/app', element: <Shell/>, children: [
    { index: true, element: <Dashboard/> }, { path: 'overview', element: <Dashboard/> }, { path: 'assessment', element: <Assessment/> },
    { path: 'careers', element: <Careers/> }, { path: 'gap', element: <Features feature="gap"/> }, { path: 'recommendations', element: <Features feature="recommendations"/> },
    { path: 'roadmap', element: <Features feature="roadmap"/> }, { path: 'progress', element: <Features feature="progress"/> }, { path: 'explainability', element: <Features feature="explainability"/> }, { path: 'settings', element: <SettingsPage/> },
  ] }, { path: '*', element: <NotFound/> },
]);
export default function App() { return <MotionConfig reducedMotion="user"><QueryClientProvider client={queryClient}><RouterProvider router={router}/></QueryClientProvider></MotionConfig>; }
