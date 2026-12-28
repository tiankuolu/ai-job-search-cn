import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles/tokens.css';
import './styles/base.css';
import './styles/delivery.css';
import './styles/document.css';
import './styles/inspector.css';
import './styles/dialogs.css';
import './styles/settings.css';

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
