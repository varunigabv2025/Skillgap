import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './app/App';
import { useSession } from './stores/session';
import './styles.css';

const theme = useSession.getState().theme;
document.documentElement.dataset.theme = theme;
useSession.subscribe((state) => { document.documentElement.dataset.theme = state.theme; });
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
