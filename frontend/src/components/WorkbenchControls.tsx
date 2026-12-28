import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Ellipsis, FileText } from 'lucide-react';

export function useMediaQuery(query: string) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const signal = window.matchMedia(query);
    const update = () => setMatches(signal.matches);
    update();
    signal.addEventListener('change', update);
    return () => signal.removeEventListener('change', update);
  }, [query]);
  return matches;
}

export function MoreActions({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const anchor = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!anchor.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
    };
  }, [open]);
  return <div className="job-options" ref={anchor} onKeyDown={event => {
    if (event.key === 'Escape' && open) {
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
      trigger.current?.focus();
    }
    if (open && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      const actions = Array.from(anchor.current!.querySelectorAll<HTMLButtonElement>('.job-options-list button:enabled'));
      const i = actions.findIndex(button => button === document.activeElement);
      const delta = event.key === 'ArrowDown' ? 1 : -1;
      actions[i < 0 ? (delta > 0 ? 0 : actions.length - 1) : (i + delta + actions.length) % actions.length]?.focus();
    }
  }}>
    <button ref={trigger} className="icon-button more-button" aria-label={label} title={label}
      aria-expanded={open} onClick={() => setOpen(!open)}><Ellipsis size={19} /></button>
    {open && <div role="group" aria-label={label} className="job-options-list" onClick={event => {
      if ((event.target as Element).closest('button:enabled')) {
        setOpen(false);
        trigger.current?.focus();
      }
    }}>{children}</div>}
  </div>;
}

export function CompanyMark({ company }: { company: string }) {
  const name = company.trim();
  const signature = Array.from(name).reduce((sum, char) => sum + char.codePointAt(0)!, 0);
  return <span aria-hidden="true" className={`company-mark tone-${signature % 5}`}>
    {name ? Array.from(name)[0].toUpperCase() : <FileText size={17} />}
  </span>;
}

// 文稿和纸飞机只出现在首次使用及尚未生成材料时。
export function DocumentArtwork() {
  return <svg className="document-artwork" aria-hidden="true" width="224" height="174" viewBox="0 0 224 174" fill="none">
    <defs>
      <linearGradient id="back-paper" x1=".1" x2=".9" y2="1">
        <stop stopColor="#d3e9ff" /><stop offset="1" stopColor="#88bdfe" />
      </linearGradient>
      <linearGradient id="fold" x1=".95" y1="0" x2=".1" y2=".9">
        <stop stopColor="#65c1ff" /><stop offset=".56" stopColor="#238cff" /><stop offset="1" stopColor="#0565ed" />
      </linearGradient>
      <filter id="page-shadow" x="-40%" y="-30%" width="180%" height="180%">
        <feDropShadow dx="1" dy="6" stdDeviation="6" floodColor="#264b78" floodOpacity=".14" />
      </filter>
    </defs>
    <g transform="rotate(-13 94 88)">
      <rect x="45" y="27" width="93" height="123" rx="9" fill="url(#back-paper)" />
      <path d="M56 44h41M56 55h58M56 65h36" stroke="white" strokeWidth="4" strokeLinecap="round" opacity=".85" />
    </g>
    <g transform="rotate(7 114 81)" filter="url(#page-shadow)">
      <rect x="69" y="14" width="99" height="131" rx="9" fill="white" stroke="#d7e3f2" />
      <circle cx="94" cy="42" r="12" fill="#e3f0ff" />
      <circle cx="94" cy="39" r="4" fill="#72adfa" />
      <path d="M87 49a7 6 0 0 1 14 0 10 10 0 0 1-14 0" fill="#72adfa" />
      <path d="M116 37h28" stroke="#6589b9" strokeWidth="5" strokeLinecap="round"/>
      <path d="M116 47h17M85 70h66M85 81h52M85 92h64M85 114h48M85 125h31" stroke="#ccdaed" strokeWidth="4" strokeLinecap="round" />
    </g>
    <g filter="url(#page-shadow)" strokeLinejoin="round">
      <path d="M127 110 202 74 181 146 160 123 149 135 147 116Z" fill="url(#fold)" stroke="#1379f5" strokeWidth="2" />
      <path d="M147 116 202 74 154 122 149 135Z" fill="#a7dafe" />
      <path d="M154 122 160 123 149 135Z" fill="#175ed1" />
      <path d="M127 110 202 74 147 116Z" fill="#62b6ff" />
    </g>
  </svg>;
}
