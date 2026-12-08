import { useEffect, useState } from 'react';
import DeliveryPage from './components/DeliveryPage';
import SettingsPage, { type ModelSettings } from './components/SettingsPage';
import { LanguageContext, type Language } from './language';
import { api } from './types';
import './styles/delivery.css';

export default function App() {
  const [showSettings, setShowSettings] = useState(window.location.hash === '#settings');
  const [language, setLanguage] = useState<Language>('zh');

  useEffect(() => {
    const updateRoute = () => setShowSettings(window.location.hash === '#settings');
    window.addEventListener('hashchange', updateRoute);
    void api<ModelSettings>('/model-settings').then(data => setLanguage(data.ui_language)).catch(() => {});
    return () => window.removeEventListener('hashchange', updateRoute);
  }, []);
  useEffect(() => { document.documentElement.lang = language === 'en' ? 'en' : 'zh-CN'; }, [language]);

  function openSettings() { window.location.hash = 'settings'; }
  function back() {
    window.history.replaceState(null, '', window.location.pathname);
    setShowSettings(false);
  }

  return <LanguageContext.Provider value={language}>
    {showSettings ? <SettingsPage onSaved={setLanguage} onBack={back} /> : <DeliveryPage onSettings={openSettings} />}
  </LanguageContext.Provider>;
}
