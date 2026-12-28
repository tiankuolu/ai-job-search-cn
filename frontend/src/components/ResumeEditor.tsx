import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type ReactNode } from 'react';
import { CircleAlert, Expand, FileText, List, LoaderCircle, Minimize2 } from 'lucide-react';
import { api } from '../types';
import { useLanguage } from '../language';

export type ResumeEditorHandle = { flush: () => Promise<number>; highlight: (word: string) => void; restoreText: (from: string, to: string) => void };
type EditorDocument = { document: string; revision: number; dirty: boolean };
type Props = {
  packageId: string; readOnly: boolean; needsExport: boolean; downloads: ReactNode; statusLabel: string;
  onSaved: () => void; onUnsaved: (value: boolean) => void; onReady: (value: boolean) => void; onFindJob: () => void;
};

export default forwardRef<ResumeEditorHandle, Props>(function ResumeEditor({ packageId, readOnly, needsExport, downloads, statusLabel, onSaved, onUnsaved, onReady, onFindJob }, ref) {
  const t = useLanguage();
  const frame = useRef<HTMLIFrameElement>(null);
  const callbacks = useRef({ onSaved, onUnsaved, onReady, onFindJob });
  callbacks.current = { onSaved, onUnsaved, onReady, onFindJob };
  const readOnlyRef = useRef(readOnly);
  readOnlyRef.current = readOnly;
  const mounted = useRef(false);
  const version = useRef(0);
  const content = useRef('');
  const saved = useRef('');
  const loaded = useRef(false);
  const timer = useRef<number | undefined>(undefined);
  const saving = useRef<Promise<void> | null>(null);
  const snapshot = useRef<{ resolve: (value: string) => void; requestId: string } | null>(null);
  const [document, setDocument] = useState('');
  const [fields, setFields] = useState<Text[] | null>(null);
  const template = useRef<HTMLTemplateElement | null>(null);
  function toggleFields() {
    if (fields) { template.current = null; setFields(null); return; }
    const copy = window.document.createElement('template');
    copy.innerHTML = content.current;
    const walker = window.document.createTreeWalker(copy.content, NodeFilter.SHOW_TEXT);
    const nodes: Text[] = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (node.textContent?.trim() && node.textContent.trim() !== '|') nodes.push(node as Text);
    }
    template.current = copy;
    setFields(nodes);
  }
  const [status, setStatus] = useState('正在加载简历…');
  const [error, setError] = useState('');
  const [height, setHeight] = useState(1123);
  const [expanded, setExpanded] = useState(false);
  const zoomLabel = expanded ? t('收起编辑', 'Exit full screen') : t('放大编辑', 'Full screen');
  const fieldLabel = fields ? t('返回排版预览', 'Return to preview') : t('分段编辑', 'Edit sections');

  useEffect(() => {
    if (!expanded) return;
    const dismiss = (event: KeyboardEvent) => {
      if (!event.isComposing && event.key === 'Escape') setExpanded(false);
    };
    window.addEventListener('keydown', dismiss);
    return () => window.removeEventListener('keydown', dismiss);
  }, [expanded]);

  function post(type: string, data: Record<string, unknown> = {}) {
    frame.current?.contentWindow?.postMessage({ type, packageId, ...data }, '*');
  }

  async function drain() {
    if (saving.current) return saving.current;
    saving.current = (async () => {
      while (content.current !== saved.current) {
        const current = content.current;
        if (mounted.current) { setStatus('正在保存修改…'); setError(''); }
        const result = await api<{ revision: number }>(`/delivery/packages/${packageId}/resume`, {
          method: 'PATCH', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: current, base_revision: version.current }),
        });
        version.current = result.revision;
        saved.current = current;
      }
      if (mounted.current) { setStatus('修改已保存，需要重新导出'); callbacks.current.onUnsaved(false); callbacks.current.onSaved(); }
    })();
    try { await saving.current; }
    catch (reason) {
      if (mounted.current) { setError((reason as Error).message); setStatus('保存失败'); callbacks.current.onUnsaved(true); }
      throw reason;
    } finally { saving.current = null; }
  }

  useImperativeHandle(ref, () => ({
    highlight: (word: string) => post('resume.highlight', { word }),
    restoreText: (from: string, to: string) => post('resume.restore', { from, to }),
    flush: async () => {
    window.clearTimeout(timer.current);
    if (!loaded.current) throw new Error('简历尚未加载完成');
    if (!readOnlyRef.current && !template.current) {
      const current = await new Promise<string>((resolve, reject) => {
        const requestId = crypto.randomUUID();
        const timeout = window.setTimeout(() => { snapshot.current = null; reject(new Error('无法读取当前简历内容，请重新打开简历')); }, 5000);
        snapshot.current = { requestId, resolve: value => { window.clearTimeout(timeout); resolve(value); } };
        post('resume.snapshot', { requestId });
      });
      content.current = current;
    }
    if (content.current !== saved.current || saving.current) await drain();
    return version.current;
  } }), [packageId]);

  useEffect(() => {
    let cancelled = false;
    mounted.current = true;
    loaded.current = false;
    callbacks.current.onReady(false);
    api<EditorDocument | { requires_conversion: true }>(`/delivery/packages/${packageId}/resume`).then(async initial => {
      if (cancelled) return;
      let result: EditorDocument;
      if ('requires_conversion' in initial) {
        setStatus('正在生成可编辑 HTML…');
        result = await api<EditorDocument>(`/delivery/packages/${packageId}/resume/convert`, { method: 'POST' });
        if (cancelled) return;
        callbacks.current.onSaved();
      } else result = initial;
      version.current = result.revision;
      setDocument(result.document);
      setStatus(result.dirty ? '修改已保存，需要重新导出' : '点击文字即可编辑');
    }).catch(reason => { if (!cancelled) { setError((reason as Error).message); setStatus('简历加载失败'); } });
    function receive(event: MessageEvent) {
      if (event.source !== frame.current?.contentWindow || event.data?.packageId !== packageId) return;
      const message = event.data;
      if (message.type === 'resume.escape') setExpanded(false);
      if (message.type === 'resume.find-job') {
        setExpanded(false);
        callbacks.current.onFindJob();
      }
      if (message.type === 'resume.ready' && typeof message.content === 'string') {
        saved.current = message.content;
        content.current = message.content;
        loaded.current = true;
        callbacks.current.onReady(true);
        post('resume.mode', { readOnly: readOnlyRef.current });
      }
      if (message.type === 'resume.changed' && typeof message.content === 'string' && !readOnlyRef.current) {
        content.current = message.content;
        callbacks.current.onUnsaved(content.current !== saved.current);
        setStatus('正在保存修改…');
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => { void drain().catch(reason => setError((reason as Error).message)); }, 500);
      }
      if (message.type === 'resume.height' && Number.isFinite(message.height) && message.height > 0) {
        setHeight(Math.min(message.height, 12000));
      }
      if (message.type === 'resume.restore-unavailable') {
        setError('该句已修改或出现多次，请在正文中手动调整。');
      }
      const pendingSnapshot = snapshot.current;
      if (message.type === 'resume.snapshot' && pendingSnapshot && message.requestId === pendingSnapshot.requestId && typeof message.content === 'string') {
        pendingSnapshot.resolve(message.content); snapshot.current = null;
      }
    }
    window.addEventListener('message', receive);
    return () => { cancelled = true; mounted.current = false; window.clearTimeout(timer.current); window.removeEventListener('message', receive); };
  }, [packageId]);

  useEffect(() => { if (loaded.current) post('resume.mode', { readOnly }); }, [readOnly]);
  useEffect(() => {
    if (!needsExport && loaded.current && content.current === saved.current) setStatus(version.current > 0 ? '修改已导出' : '点击文字即可编辑');
  }, [needsExport]);

  return <div className={`resume-editor ${expanded ? 'expanded' : ''}`}>
    <header className="resume-editor-toolbar">
      <div className="document-name"><FileText size={17}/><h2>{t('定制简历', 'Résumé')}</h2>
        <span role="status" title={status}>{error ? <CircleAlert size={14}/> : status.includes('正在') ?
          <LoaderCircle className="spin" size={14}/> : null}
          {readOnly && loaded.current ? t('只读', 'Read only') : status === '点击文字即可编辑' || status === '修改已导出' ? statusLabel : status}</span>
      </div>
      <div className="editor-actions">
        {!readOnly && document && <button disabled={!loaded.current} aria-label={fieldLabel} title={fieldLabel} aria-pressed={!!fields} onClick={toggleFields}>
          {fields ? <FileText size={16}/> : <List size={17}/>}<span>{fieldLabel}</span></button>}
        {downloads}
        <button aria-label={zoomLabel} title={zoomLabel} aria-pressed={expanded} onClick={() => setExpanded(value => !value)}>
          {expanded ? <Minimize2 size={16}/> : <Expand size={16}/>}</button>
      </div>
    </header>
    {error && <p className="editor-error" role="alert">{error}</p>}
    <div className="resume-editor-area">
      {fields && <div className="resume-fields">{fields.map((node, i) =>
        <textarea key={i} aria-label={`简历文本 ${i + 1}`} readOnly={readOnly} defaultValue={node.data}
          rows={Math.max(1, Math.ceil(node.data.length / 24))}
          onChange={event => {
            node.data = event.target.value;
            if (node.parentElement?.matches('a[href^="mailto:"]')) node.parentElement.setAttribute('href', 'mailto:' + node.data.trim());
            content.current = template.current!.innerHTML;
            post('resume.fields', { content: content.current });
            callbacks.current.onUnsaved(content.current !== saved.current);
            setStatus('正在保存修改…');
            window.clearTimeout(timer.current);
            timer.current = window.setTimeout(() => { void drain().catch(() => {}); }, 500);
          }} />
      )}</div>}
      <div hidden={!!fields} className="resume-editor-paper" style={{ height }}>
        {document && <iframe ref={frame} title="可编辑简历" sandbox="allow-scripts" srcDoc={document} style={{ width: '100%', height }} />}
      </div>
    </div>
  </div>;
});
