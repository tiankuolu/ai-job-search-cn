import { createContext, useContext } from 'react';

export type Language = 'zh' | 'en';
export const LanguageContext = createContext<Language>('zh');
export function useLanguage() {
  const language = useContext(LanguageContext);
  return (zh: string, en: string) => language === 'en' ? en : zh;
}
