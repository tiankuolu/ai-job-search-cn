import { useEffect, useRef, useState } from 'react';
import {
  ArrowDownToLine, ArrowRight, BadgeCheck, Bookmark, BriefcaseBusiness, ChartNoAxesColumn,
  Check, CheckCheck, ChevronDown, CircleAlert, CircleCheck, Clock3, Copy, ExternalLink, FileCheck2,
  FileText, Globe, History, ImageDown, ListFilter, LoaderCircle, MapPin, Maximize2, MessageCircle,
  PanelLeft, PanelRight, Paperclip, Plus, RefreshCw, Search, Send, Settings, Sparkles, Trash2, X,
} from 'lucide-react';
import { api, dateTime } from '../types';
import AddJobDialog from './AddJobDialog';
import ResumeEditor, { type ResumeEditorHandle } from './ResumeEditor';
import WebsiteProjectsCard, { type WebsiteProjectText } from './WebsiteProjectsCard';
import SupplementCards from './SupplementCards';
import ResumeScore, { VersionChanges, PdfCheck, type KeywordReview } from './ResumeScore';
import { useLanguage } from '../language';
import { CompanyMark, DocumentArtwork, MoreActions, useMediaQuery } from './WorkbenchControls';

type Platform = 'boss' | 'liepin' | 'nowcoder' | 'shixiseng';
const platformNames: Record<Platform, string> = { boss: 'BOSS直聘', liepin: '猎聘', nowcoder: '牛客', shixiseng: '实习僧' };
const jdSections = [
  ['responsibilities', '岗位职责', 'Responsibilities'],
  ['requirements', '任职要求', 'Requirements'],
  ['bonus', '加分项', 'Preferred qualifications'],
  ['details', '其他详情', 'Other details'],
] as const;
type Job = { id: string; platform?: Platform | 'manual'; origin?: string; title: string; company: string; url: string; city: string; description: string; manual_sent_at?: string; structure_pending?: boolean; fields?: Partial<Record<typeof jdSections[number][0], string>> | null; match: { eligible: boolean; status?: string; reason: string; evidence: string; requirements?: { requirement: string; kind: string; fact_ids: string[] }[] } };
type Package = { pdf_sha256?: string; image_sha256?: string; receipt?: {pdf_sent?: boolean; image_sent?: boolean}; delivery_original?: {image?: string}; pdf_approval?: {revision: number; sha: string}; id: string; job_id: string; platform?: Platform; company: string; title: string; status: string; greeting: string; created_at: string; sent_at?: string; attempted_at?: string; html?: string; preview_only?: boolean; resume_dirty?: boolean; editor_revision?: number; exported_revision?: number; website_projects?: WebsiteProjectText[]; website_projects_revision?: number; keyword_reviews?: Record<string, KeywordReview> };
type FavoritesResult = { imported: string[]; skipped: number; pages_scanned: number; failures: { page: number; message: string }[] };
type BatchReport = { remaining: number; items: {id: string; status: string; error?: string}[] };
type Task = { id: string; action: string; status: string; progress: string; error: string | null; created_at: string; job_ids?: string[]; package_ids?: string[]; current_job_id?: string; platform?: Platform; result?: BatchReport | FavoritesResult | AttachmentReport | null };
type AttachmentReport = { scanned: number; items: { contact: string; title: string; filename?: string; message: string }[] };
type Snapshot = { recruitment_service?: 'bundled'; attachment_monitor?: boolean; configured: boolean; jobs: Job[]; packages: Package[]; tasks: Task[] };
type Panel = 'jd' | 'ats' | 'pdf' | 'materials' | 'versions' | 'application';
const inspectorTabs = [
  ['jd', '岗位 JD', 'Job description', '岗位', 'Job', BriefcaseBusiness],
  ['ats', 'ATS 匹配', 'ATS match', '匹配', 'ATS', ChartNoAxesColumn],
  ['pdf', 'PDF 检查', 'PDF check', '检查', 'PDF', FileCheck2],
  ['materials', '申请材料', 'Materials', '材料', 'Notes', MessageCircle],
  ['versions', '版本', 'Versions', '版本', 'History', History],
  ['application', '投递', 'Application', '投递', 'Apply', Send],
] as const;
const activeTask = (task: Task) => ['running', 'queued'].includes(task.status);
const packageUrl = (pack: Package, kind: string) => `/api/delivery/packages/${pack.id}/${kind}`;
const sourceName = (job: Job) => job.platform === 'manual' ? '手动导入' : platformNames[job.platform || 'boss'];
const jobState = (job: Job, pack: Package | undefined, hasReceipt: boolean) =>
  job.manual_sent_at || hasReceipt ? '已投递' : job.match.status === 'pending' ? '待分析' : stateLabel(pack);

function stateLabel(pack?: Package) {
  if (!pack) return '待准备材料';
  if (pack.status === 'ready' && !pack.resume_dirty) return '可投递';
  return ({ ready: '待确认', sent: '已投递', needs_verification: '待核实', sending: '正在投递' } as Record<string, string>)[pack.status] || '待确认';
}

export default function DeliveryPage({ onSettings }: { onSettings: () => void }) {
  const t = useLanguage();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [selectedId, setSelectedId] = useState(() => localStorage.getItem('job-workspace-selected') || '');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('全部岗位');
  const [companyFilter, setCompanyFilter] = useState('all');
  const [panel, setPanel] = useState<Panel>('jd');
  const [modal, setModal] = useState<'batch' | 'search' | 'attachments' | 'favorites' | 'settings' | 'jd' | 'revision' | 'regenerate' | 'keyword-review' | null>(null);
  const [versionId, setVersionId] = useState('');
  const [addingJob, setAddingJob] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [railHidden, setRailHidden] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [inspectorHidden, setInspectorHidden] = useState(false);
  const [mobilePane, setMobilePane] = useState<'resume' | 'details' | null>(null);
  const overlayRail = useMediaQuery('(max-width: 1140px)');
  const singlePane = useMediaQuery('(max-width: 840px)');
  const showRail = overlayRail ? drawerOpen : !railHidden;
  const railToggle = useRef<HTMLButtonElement>(null);
  const searchField = useRef<HTMLInputElement>(null);
  const inspectorArea = useRef<HTMLDivElement>(null);
  const documentArea = useRef<HTMLElement>(null);
  const [bossApplyTaskId, setBossApplyTaskId] = useState('');
  const [loginTaskId, setLoginTaskId] = useState('');
  const [deletingJob, setDeletingJob] = useState(false);
  const [platform, setPlatform] = useState<Platform>('boss');
  const [keywords, setKeywords] = useState('Agent 应用开发,科研 Agent,Python 后端');
  const [limit, setLimit] = useState(10);
  const [favoritePages, setFavoritePages] = useState(2);
  const [prepare, setPrepare] = useState(false);
  const [analyzeSearch, setAnalyzeSearch] = useState(false);
  const [includeWebsiteProjects, setIncludeWebsiteProjects] = useState(false);
  const [includeEnglishResume, setIncludeEnglishResume] = useState(false);
  const [includeSelfDescription, setIncludeSelfDescription] = useState(false);
  const [connection, setConnection] = useState<Partial<Record<Platform, { loggedIn: boolean; canSubmit: boolean; message: string }>>>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [batch, setBatch] = useState<Record<string, {pdf: string; image: string; greeting: string; url: string}>>({});
  const [greeting, setGreeting] = useState('');
  const [revision, setRevision] = useState('');
  const [notice, setNotice] = useState('');
  const pollVersion = useRef(0);
  const selectedButton = useRef<HTMLButtonElement>(null);
  const resumeEditor = useRef<ResumeEditorHandle>(null);
  const [editorReady, setEditorReady] = useState(false);
  const [editorReload, setEditorReload] = useState(0);
  const [editorUnsaved, setEditorUnsaved] = useState(false);
  const [exportRequest, setExportRequest] = useState<{ taskId: string; packageId: string; continueAfter: boolean; downloadPng: boolean } | null>(null);

  async function refresh() {
    const version = ++pollVersion.current;
    const next = await api<Snapshot>('/delivery');
    if (version === pollVersion.current) setSnapshot(next);
    return next;
  }

  useEffect(() => {
    let mounted = true;
    async function poll() {
      try {
        const version = ++pollVersion.current;
        const next = await api<Snapshot>('/delivery');
        if (mounted && version === pollVersion.current) setSnapshot(next);
      } catch (reason) { if (mounted) setError((reason as Error).message); }
    }
    void poll();
    const timer = window.setInterval(() => void poll(), 3000);
    return () => { mounted = false; window.clearInterval(timer); };
  }, []);

  const jobs = snapshot?.jobs || [];
  const job = jobs.find(item => item.id === selectedId) || jobs[0];
  const packages = snapshot?.packages || [];
  const sentJobIds = new Set(packages.filter(item => item.status === 'sent').map(item => item.job_id));
  const hasReceipt = !!job && sentJobIds.has(job.id);
  const packageFor = (id: string) => packages.find(pack => pack.job_id === id);
  const pack = job ? packages.find(item => item.id === versionId && item.job_id === job.id) || packageFor(job.id) : undefined;
  const versions = job ? packages.filter(item => item.job_id === job.id) : [];
  const activeTasks = snapshot?.tasks.filter(activeTask) || [];
  const active = activeTasks[0];
  const relevant = (task: Task, id: string) => task.current_job_id === id || task.job_ids?.includes(id) || task.package_ids?.some(key => packages.some(item => item.id === key && item.job_id === id)) || false;
  const isJobWorking = (id: string) => activeTasks.some(task => relevant(task, id));
  const jobActive = job ? activeTasks.find(task => relevant(task, job.id)) : undefined;
  const structureTask = job && snapshot?.tasks.find(task => task.action === 'structure-jd' && relevant(task, job.id));
  const jobTask = job && snapshot?.tasks.find(task => relevant(task, job.id));
  const failure = jobTask && ['failed', 'interrupted'].includes(jobTask.status) ? jobTask : undefined;
  const latestTask = snapshot?.tasks[0];
  const bossApplyTask = snapshot?.tasks.find(task => task.id === bossApplyTaskId);
  const loginTask = snapshot?.tasks.find(task => task.id === loginTaskId);
  const attachmentTask = snapshot?.tasks.find(task => task.action === 'boss-attachments');
  const report = attachmentTask?.result && 'scanned' in attachmentTask.result ? attachmentTask.result : undefined;
  const favoritesTask = snapshot?.tasks.find(task => task.action === 'boss-favorites');
  const favoritesResult = favoritesTask?.result && 'pages_scanned' in favoritesTask.result ? favoritesTask.result : undefined;
  const favoritesSummary = favoritesResult && t(
    `已读 ${favoritesResult.pages_scanned} 页，新增 ${favoritesResult.imported.length} 个，跳过重复 ${favoritesResult.skipped} 个，读取异常 ${favoritesResult.failures.length} 项。`,
    `Read ${favoritesResult.pages_scanned} pages, imported ${favoritesResult.imported.length}, skipped ${favoritesResult.skipped} duplicates, and found ${favoritesResult.failures.length} issues.`);
  const disabled = !!jobActive || submitting;
  const browserBusy = activeTasks.some(task => ['search', 'deliver', 'login', 'verify', 'boss-favorites', 'boss-apply', 'boss-attachments'].includes(task.action));
  const browserDisabled = browserBusy || submitting || !snapshot?.configured;
  const bundled = snapshot?.recruitment_service === 'bundled';
  const jobPlatform: Platform = job?.platform && job.platform !== 'manual' ? job.platform : 'boss';
  const shixiseng = /^https:\/\/(?:www\.)?shixiseng\.com\/intern\/inn_[\w-]+\/?(?:[?#]|$)/i.test(job?.url || '');
  const canDeliver = !shixiseng && !!job?.url && job.platform !== 'manual';
  const sxsLatest = job && packageFor(job.id);
  const sxsPending = job && packages.find(p => p.job_id === job.id && p.status === 'needs_verification');
  const needsAnalysis = job?.match.status === 'pending';
  const jobConnection = connection[jobPlatform];
  const companies = [...new Set(jobs.map(item => item.company.trim()))].sort((left, right) => left.localeCompare(right, 'zh-CN'));
  const filtered = jobs.filter(item => (companyFilter === 'all' || `company:${item.company.trim()}` === companyFilter) && `${item.title} ${item.company}`.toLowerCase().includes(query.toLowerCase()) && (filter === '全部岗位' || (filter === '正在处理' ? isJobWorking(item.id) : jobState(item, packageFor(item.id), sentJobIds.has(item.id)) === filter)));
  const sentCount = jobs.filter(item => item.manual_sent_at || sentJobIds.has(item.id)).length;
  const showDetails = singlePane ? (mobilePane === 'details' || (!mobilePane && !pack)) : !inspectorHidden;
  const needsFocus = useRef(false);
  const dialogOpen = !!modal || addingJob || deletingJob;

  useEffect(() => {
    if (!overlayRail) setDrawerOpen(false);
    if (dialogOpen) setDrawerOpen(false);
  }, [overlayRail, dialogOpen]);

  useEffect(() => {
    if (needsFocus.current && showRail) {
      searchField.current?.focus();
      searchField.current?.select();
      needsFocus.current = false;
    } else if (overlayRail && drawerOpen) {
      (selectedButton.current ?? searchField.current)?.focus();
    }
  }, [showRail, drawerOpen, overlayRail]);

  function closeDrawer() {
    setDrawerOpen(false);
    requestAnimationFrame(() => railToggle.current?.focus());
  }

  function findJob() {
    if (dialogOpen) return;
    if (showRail) {
      searchField.current?.focus();
      searchField.current?.select();
    } else {
      needsFocus.current = true;
      if (overlayRail) setDrawerOpen(true);
      else setRailHidden(false);
    }
  }

  useEffect(() => {
    const handleKey = (event: KeyboardEvent) => {
      if (event.isComposing || document.querySelector('dialog[open], .resume-editor.expanded')) return;
      // A login check temporarily disables its button, moving keyboard focus to the document.
      if (modal && event.key === 'Escape' && !(modal === 'keyword-review' && submitting)) {
        setModal(null);
        return;
      }
      if (dialogOpen) return;
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        findJob();
      }
      if (event.key === 'Escape' && drawerOpen) closeDrawer();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [dialogOpen, modal, submitting, showRail, drawerOpen, overlayRail]);

  useEffect(() => {
    inspectorArea.current?.scrollTo(0, 0);
  }, [job?.id, panel]);
  useEffect(() => {
    documentArea.current?.scrollTo(0, 0);
    setMobilePane(null);
  }, [job?.id, pack?.id]);

  useEffect(() => {
    if (snapshot && companyFilter !== 'all' && !snapshot.jobs.some(item => `company:${item.company.trim()}` === companyFilter)) setCompanyFilter('all');
  }, [snapshot, companyFilter]);

  useEffect(() => {
    if (!job) return;
    setSelectedId(job.id);
    setVersionId('');
    setPlatform(job.platform && job.platform !== 'manual' ? job.platform : 'boss');
    localStorage.setItem('job-workspace-selected', job.id);
    setPanel('jd');
    setNotice(''); setError(null);
    selectedButton.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [job?.id]);

  useEffect(() => { setGreeting(pack?.greeting || ''); }, [pack?.id, pack?.greeting]);
  useEffect(() => {
    if (!notice) return;
    const clear = window.setTimeout(() => setNotice(''), 4800);
    return () => window.clearTimeout(clear);
  }, [notice]);
  useEffect(() => {
    if (!bossApplyTask) return;
    if (bossApplyTask.current_job_id) setSelectedId(bossApplyTask.current_job_id);
    if (!activeTask(bossApplyTask)) setBossApplyTaskId('');
  }, [bossApplyTask?.current_job_id, bossApplyTask?.status]);
  useEffect(() => {
    if (!loginTask || activeTask(loginTask)) return;
    setLoginTaskId('');
    const target = loginTask.platform || 'boss';
    if (loginTask.error) {
      const message = loginTask.error;
      setConnection(current => ({ ...current, [target]: { loggedIn: false, canSubmit: false, message } }));
      setError(message);
    } else void checkConnection(target);
  }, [loginTask?.id, loginTask?.status]);
  useEffect(() => {
    if (modal === 'search' || modal === 'settings') void checkConnection(platform);
    if (modal === 'favorites' || modal === 'attachments' || (modal === 'batch' && bundled)) void checkConnection('boss');
  }, [modal, platform]);
  useEffect(() => { setEditorReady(false); setEditorUnsaved(false); }, [pack?.id]);
  useEffect(() => {
    if (!exportRequest) return;
    const task = snapshot?.tasks.find(item => item.id === exportRequest.taskId);
    if (!task || activeTask(task)) return;
    if (task.status === 'completed' && exportRequest.continueAfter && pack?.id === exportRequest.packageId) setPanel('application');
    if (task.status === 'completed' && exportRequest.downloadPng) {
      const link = document.createElement('a');
      link.href = `/api/delivery/packages/${exportRequest.packageId}/image`;
      link.download = '';
      document.body.appendChild(link);
      link.click();
      link.remove();
    }
    setExportRequest(null);
  }, [snapshot, exportRequest]);
  const previousPackage = useRef(pack?.id);
  const previousJob = useRef(job?.id);
  useEffect(() => {
    if (pack && previousJob.current === job?.id && previousPackage.current !== pack.id && !versionId) setPanel(pack.status === 'ready' ? 'ats' : 'application');
    previousJob.current = job?.id;
    previousPackage.current = pack?.id;
  }, [job?.id, pack?.id, versionId]);
  const previousStatus = useRef({ job: job?.id, status: pack?.status });
  useEffect(() => {
    if (!versionId && previousStatus.current.job === job?.id && previousStatus.current.status !== pack?.status && (pack?.status === 'sent' || pack?.status === 'needs_verification')) setPanel('application');
    previousStatus.current = { job: job?.id, status: pack?.status };
  }, [job?.id, pack?.status]);

  async function openSettings() {
    try {
      if (editorUnsaved && resumeEditor.current) await resumeEditor.current.flush();
      if (pack?.status === 'ready' && greeting !== pack.greeting && greeting.trim() && !await saveGreeting()) return;
      onSettings();
    } catch (reason) { setError((reason as Error).message); }
  }

  async function submit(action: string, body: unknown = {}) {
    setSubmitting(true); setError(null); setNotice('');
    try {
      if (action === 'prepare' && editorUnsaved && resumeEditor.current) await resumeEditor.current.flush();
      if (action === 'prepare' && pack?.status === 'ready' && greeting !== pack.greeting && greeting.trim()) {
        if (!await saveGreeting()) return false;
        setSubmitting(true);
      }
      const payload = action === 'prepare' || action === 'search' ? { ...(body as Record<string, unknown>), include_website_projects: includeWebsiteProjects, include_english_resume: includeEnglishResume, include_self_description: includeSelfDescription } : body;
      const task = await api<Task>(`/delivery/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (action === 'prepare') setVersionId('');
      await refresh();
      if (action.startsWith('login')) setLoginTaskId(task.id);
      else if (action !== 'imports/boss-favorites' && !action.startsWith('attachments')) setModal(null);
      return true;
    } catch (reason) { setError((reason as Error).message); return false; }
    finally { setSubmitting(false); }
  }

  async function onJobSaved(id: string, analyze: boolean) {
    const state = await refresh();
    setSelectedId(id); setFilter('全部岗位'); setCompanyFilter('all'); setQuery(''); setAddingJob(false);
    if (analyze && state.jobs.find(item => item.id === id)?.match.status === 'pending' &&
        !state.tasks.some(task => activeTask(task) && (task.current_job_id === id || task.job_ids?.includes(id) ||
          task.package_ids?.some(key => state.packages.some(item => item.id === key && item.job_id === id))))) {
      await submit('analyze', { job_ids: [id] });
    }
  }

  async function checkConnection(target: Platform) {
    if (!snapshot?.configured) {
      setConnection(current => ({ ...current, [target]: {
        loggedIn: false, canSubmit: false,
        message: t('当前为手动模式。用 start-integrated.ps1 启动工作台即可使用内置招聘服务。', 'Manual mode. Launch start-integrated.ps1 for the built-in recruiting service.'),
      } }));
      return;
    }
    setSubmitting(true); setError(null);
    try {
      const result = await api<{ logged_in: boolean; initialized: boolean; can_submit?: boolean }>(`/delivery/connection?platform=${target}`);
      setConnection(current => ({ ...current, [target]: { loggedIn: result.logged_in, canSubmit: target === 'boss' || result.can_submit === true,
        message: result.logged_in ? '账号已登录' : result.initialized ? '请在浏览器中完成登录' : '请打开登录浏览器' } }));
    } catch (reason) {
      const message = (reason as Error).message;
      setConnection(current => ({ ...current, [target]: { loggedIn: false, canSubmit: false, message } }));
      setError(message);
    }
    finally { setSubmitting(false); }
  }

  async function deleteJob() {
    if (!job) return;
    setSubmitting(true); setError(null);
    try {
      if (editorUnsaved && resumeEditor.current) await resumeEditor.current.flush();
      await api(`/delivery/jobs/${job.id}`, { method: 'DELETE' });
      localStorage.removeItem(`job-workspace-step-${job.id}`);
      localStorage.removeItem('job-workspace-selected');
      await refresh(); setSelectedId(''); setPanel('jd'); setDeletingJob(false);
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function applyGreetingTemplate() {
    if (!pack) return;
    setSubmitting(true); setError(null);
    try {
      const template = await api<{ greeting: string }>(`/delivery/packages/${pack.id}/greeting/template`);
      if (previousPackage.current !== pack.id) return;
      setGreeting(template.greeting); setNotice('');
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function saveGreeting() {
    if (!pack) return false;
    setSubmitting(true); setError(null);
    try {
      await api(`/delivery/packages/${pack.id}/greeting`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ greeting }) });
      await refresh(); return true;
    } catch (reason) { setError((reason as Error).message); return false; }
    finally { setSubmitting(false); }
  }

  async function copyGreeting() {
    try {
      await navigator.clipboard.writeText(greeting);
      setNotice(t('打招呼语已复制', 'Message copied'));
    } catch {
      setError(t('无法访问剪贴板，请选中打招呼语手动复制。', 'Clipboard unavailable. Select the message to copy it manually.'));
    }
  }

  async function openSxs() {
    if (!job) return;
    setSubmitting(true); setError(null);
    try {
      await api('/delivery/imports/url/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: job.url }) });
      setNotice('请在打开的工作台浏览器中登录实习僧，确认在线简历姓名和邮箱后再投递。');
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  const batchRows = filtered.flatMap(item => {
    const current = packageFor(item.id);
    if (!current || current.platform !== 'boss' || current.status !== 'ready' || !item.url ||
        !current.greeting?.trim() || !current.image_sha256 || !current.pdf_sha256 ||
        current.resume_dirty || current.preview_only || item.manual_sent_at || isJobWorking(item.id) ||
        (current.editor_revision ?? 0) !== (current.exported_revision ?? 0) ||
        packages.some(p => p.job_id === item.id && ['sent','needs_verification','sending'].includes(p.status)) ||
        (current.id === pack?.id && (editorUnsaved || greeting !== current.greeting))) return [];
    return [{current, approval: {pdf: current.pdf_approval?.sha || current.pdf_sha256,
      image: current.image_sha256, greeting: current.greeting, url: item.url}}];
  });
  const batchIds = Object.keys(batch);
  const batchReady = batchIds.length > 0 && batchIds.every(id => batchRows.some(row =>
    row.current.id === id && JSON.stringify(row.approval) === JSON.stringify(batch[id])));
  const lastBatch = snapshot?.tasks.find(task => task.action === 'deliver' && task.result && 'remaining' in task.result)?.result as BatchReport | undefined;

  async function send() {
    if (!pack) return;
    if (greeting !== pack.greeting && !await saveGreeting()) return;
    await submit('send', { package_ids: [pack.id] });
  }

  async function setManualDelivery(sent: boolean) {
    if (!job) return;
    setSubmitting(true); setError(null);
    try {
      await api(`/delivery/jobs/${job.id}/manual-delivery`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sent }),
      });
      await refresh();
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function selectJob(id: string) {
    try {
      if (editorUnsaved && resumeEditor.current) await resumeEditor.current.flush();
      if (pack?.status === 'ready' && greeting !== pack.greeting && greeting.trim() && !await saveGreeting()) return;
      setSelectedId(id);
      if (drawerOpen) closeDrawer();
    } catch (reason) { setError((reason as Error).message); }
  }

  const [review, setReview] = useState<{id: string; revision: number; image: string; sha: string; name: string} | null>(null);
  async function formalPdf(current: Package, approval = '') {
    setSubmitting(true); setError(null);
    try {
      const revision = await resumeEditor.current!.flush();
      if (approval && (review?.id !== current.id || review.revision !== revision)) throw new Error('简历已变化，请重新审核');
      const result = await api<{image: string; sha: string; name: string}>(`/delivery/packages/${current.id}/formal-pdf?revision=${revision}&approve=${approval}`, {method: 'POST'});
      if (!approval) setReview({ ...result, revision, id: current.id });
      else {
        setReview(null);
        await refresh();
        setNotice('正式 PDF 已审核，收到附件请求时可发送。');
      }
    } catch (reason) { setReview(null); setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function selectVersion(id: string) {
    try {
      if (editorUnsaved && resumeEditor.current) await resumeEditor.current.flush();
      if (pack?.status === 'ready' && greeting !== pack.greeting && !await saveGreeting()) return;
      setVersionId(id);
      setPanel('versions');
    } catch (reason) { setError((reason as Error).message); }
  }

  async function exportMaterials(continueAfter: boolean, downloadPng = false) {
    if (!pack || !resumeEditor.current) return;
    setSubmitting(true); setError(null);
    try {
      const expectedRevision = await resumeEditor.current.flush();
      if (pack.status === 'ready' && greeting !== pack.greeting) await api(`/delivery/packages/${pack.id}/greeting`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ greeting }) });
      const task = await api<Task>('/delivery/export', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ package_ids: [pack.id], expected_revision: expectedRevision }) });
      setExportRequest({ taskId: task.id, packageId: pack.id, continueAfter, downloadPng });
      setModal(null);
      await refresh();
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function applyKeywords(revision: number, placements: Record<string, string>) {
    if (!pack || !resumeEditor.current) return;
    const savedRevision = await resumeEditor.current.flush();
    if (savedRevision !== revision) throw new Error(t('简历已发生修改，请核对最新预览后再应用关键词。', 'The draft changed. Review the latest version before applying keywords.'));
    await api(`/delivery/packages/${pack.id}/keyword-placements`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ revision, placements }),
    });
    setEditorReady(false);
    setEditorReload(value => value + 1);
    setModal(null);
    setPanel('ats');
    await refresh().catch(reason => setError((reason as Error).message));
  }

  const progressText = jobActive?.progress || (hasReceipt || job?.manual_sent_at ? t('已投递', 'Submitted') :
    pack?.status === 'needs_verification' ? t('发送结果待核实', 'Delivery needs verification') :
    editorUnsaved ? t('正在保存简历修改…', 'Saving résumé…') : pack?.resume_dirty ? t('草稿已保存', 'Draft saved') :
    pack ? t('材料已确认', 'Materials confirmed') : needsAnalysis ? t('JD 待分析', 'Job awaiting analysis') : t('岗位分析已完成', 'Job analysis complete'));

  async function generateWebsiteProjects() {
    if (!pack) return;
    setSubmitting(true); setError(null);
    try {
      const expectedRevision = resumeEditor.current ? await resumeEditor.current.flush() : pack.editor_revision || 0;
      await api('/delivery/website-projects', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ package_ids: [pack.id], expected_revision: expectedRevision }) });
      await refresh();
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  async function generateSupplement(kind: 'english_resume' | 'self_description') {
    if (!pack) return;
    setSubmitting(true); setError(null);
    try {
      const expectedRevision = resumeEditor.current ? await resumeEditor.current.flush() : pack.editor_revision || 0;
      await api(`/delivery/supplements/${kind}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ package_ids: [pack.id], expected_revision: expectedRevision }) });
      await refresh();
    } catch (reason) { setError((reason as Error).message); }
    finally { setSubmitting(false); }
  }

  const websiteProjectsOption = <fieldset className="generation-options"><legend>同时生成（可多选）</legend>
    <label className="website-projects-option"><input type="checkbox" checked={includeEnglishResume} disabled={disabled} onChange={event => setIncludeEnglishResume(event.target.checked)} />中英文简历</label>
    <label className="website-projects-option"><input type="checkbox" checked={includeWebsiteProjects} disabled={disabled} onChange={event => setIncludeWebsiteProjects(event.target.checked)} />项目职责和项目描述</label>
    <label className="website-projects-option"><input type="checkbox" checked={includeSelfDescription} disabled={disabled} onChange={event => setIncludeSelfDescription(event.target.checked)} />自我描述</label>
  </fieldset>;

  return <div className="application-workspace" data-rail={showRail ? 'open' : 'closed'} data-inspector={showDetails ? 'open' : 'closed'}>
    {!dialogOpen && !drawerOpen && <a className="workspace-skip" href="#application-main">{t('跳到申请内容', 'Skip to application')}</a>}
    {overlayRail && drawerOpen && <button className="rail-curtain" tabIndex={-1} aria-label={t('收起岗位列表', 'Dismiss sidebar')} onClick={closeDrawer} />}
    <aside id="job-list" className="job-sidebar" aria-label={t('岗位列表', 'Job list')} inert={dialogOpen || !showRail}>
      <header className="workspace-brand">
        <img className="brand-icon" src="/job-agent.svg" alt="" width="36" height="36"/>
        <strong>{t('求职工作台', 'Job Search')}</strong>
        <button className="icon-button add-job" title={t('添加 JD', 'Add job')} aria-label={t('添加 JD', 'Add job')} onClick={() => setAddingJob(true)}><Plus size={19}/></button>
        {overlayRail && <button className="icon-button" aria-label={t('关闭侧栏', 'Close sidebar')} onClick={closeDrawer}><X size={18}/></button>}
      </header>
      <div className="rail-search">
        <label className="job-search"><Search size={16} />
          <input ref={searchField} type="search" aria-keyshortcuts="Control+k Meta+k" aria-label={t('搜索公司或岗位', 'Search companies or jobs')}
            placeholder={t('搜索公司或岗位', 'Search your jobs')} value={query} onChange={event => setQuery(event.target.value)} />
        </label>
        <button className="icon-button" aria-controls="job-filters" aria-label={t('筛选公司', 'Filter companies')}
          title={companyFilter === 'all' ? t('筛选公司', 'Filter companies') : companyFilter.slice('company:'.length) || t('公司未填写', 'Unspecified')}
          aria-expanded={filtersOpen}
          data-active={companyFilter !== 'all'} onClick={() => setFiltersOpen(!filtersOpen)}><ListFilter size={17}/></button>
      </div>
      <div id="job-filters" hidden={!filtersOpen}>
        <label className="job-company-filter"><span>{t('公司', 'Company')}</span>
          <select aria-label={t('筛选岗位公司', 'Filter by company')} value={companyFilter} onChange={event => setCompanyFilter(event.target.value)}>
            <option value="all">{t('全部公司', 'All companies')}</option>
            {companies.map(company => <option key={company} value={`company:${company}`}>{company || t('公司未填写', 'Unspecified')}</option>)}
          </select>
        </label>
      </div>
      <nav className="rail-shortcuts" aria-label={t('岗位来源', 'Job sources')}>
        <button onClick={() => setModal('search')}><Globe size={18} />{t('搜索岗位', 'Find jobs')}</button>
        <button onClick={() => { setError(null); setModal('favorites'); }}><Bookmark size={18} />{t('导入 BOSS 收藏', 'Import BOSS favorites')}</button>
        <button onClick={() => { setError(null); setModal('attachments'); }}><Paperclip size={18} />{t('BOSS 附件简历', 'BOSS attachments')}{snapshot?.attachment_monitor && <small>{t('检查中', 'On')}</small>}</button>
        <button onClick={() => { setError(null); setBatch({}); setModal('batch'); }}><Send size={18}/>{t('BOSS 批量投递', 'BOSS batch delivery')}</button>
      </nav>
      {favoritesTask && <details className="sidebar-import"><summary>{t('最近一次收藏导入', 'Last import')}</summary>
        <p role="status">{favoritesSummary || favoritesTask.error || favoritesTask.progress}</p>
      </details>}
      <div className="job-list-heading">
        <h2>{t('我的岗位', 'My jobs')} <span>{filtered.length}</span></h2>
        <label>{filter === '全部岗位' ? t('全部', 'All') : filter}<ChevronDown size={13}/>
          <select aria-label={t('筛选岗位状态', 'Filter by status')} value={filter} onChange={event => setFilter(event.target.value)}>
            {['全部岗位', '正在处理', '待分析', '待准备材料', '待确认', '可投递', '已投递', '待核实'].map(value => <option key={value}>{value}</option>)}
          </select>
        </label>
      </div>
      <nav className="job-list" data-compact={jobs.length > 5} aria-label={t('已保存岗位', 'Saved jobs')}>
        {!snapshot && <p className="sidebar-empty">{t('正在读取岗位…', 'Loading jobs…')}</p>}
        {snapshot && !filtered.length && <section className="sidebar-empty">
          <p>{jobs.length ? t('未找到符合条件的岗位', 'No matching jobs') : t('添加的岗位会显示在这里', 'Your saved jobs will appear here')}</p>
          {jobs.length > 0 && <button className="text-button" onClick={() => { setFilter('全部岗位'); setCompanyFilter('all'); setQuery(''); }}>{t('清除筛选', 'Clear filters')}</button>}
        </section>}
        {filtered.map(item => {
          const value = packageFor(item.id);
          const working = isJobWorking(item.id);
          const status = jobState(item, value, sentJobIds.has(item.id));
          return <button key={item.id} ref={job?.id === item.id ? selectedButton : undefined}
            className={`job-list-item ${job?.id === item.id ? 'selected' : ''}`}
            aria-current={job?.id === item.id ? 'page' : undefined} onClick={() => void selectJob(item.id)}
            title={[item.title, item.company, item.city, sourceName(item)].filter(Boolean).join(' · ')}>
            <CompanyMark company={item.company}/>
            <span className="job-summary">
              <strong className="job-title">{item.title}</strong>
              <span className="job-company">{[item.company || sourceName(item), item.city].filter(Boolean).join(' · ')}</span>
              <span className={`job-status ${status === '已投递' ? 'sent' : value?.status || ''}`}>
                {working ? <LoaderCircle className="spin" size={13}/> : status === '已投递' ? <CheckCheck size={14}/> :
                  status === '待核实' ? <CircleAlert size={13}/> : status === '可投递' ? <CircleCheck size={13}/> : <Clock3 size={13}/>}
                {working && status !== '已投递' ? '正在处理' : status}
              </span>
            </span>
          </button>;
        })}
      </nav>
      <footer className="sidebar-footer">
        <button onClick={() => { setError(null); setModal('settings'); }} title={t('招聘平台', 'Job platforms')}>
          <BriefcaseBusiness size={17}/><span>{t('招聘平台', 'Job platforms')}</span>
          <small className={snapshot?.configured ? 'configured' : ''}>{bundled ? t('内置服务', 'Built-in') : snapshot?.configured ? t('已配置', 'Configured') : t('手动模式', 'Manual')}</small>
        </button>
        <div><span><CheckCheck size={16} />{t(`已投递 ${sentCount} 个岗位`, `${sentCount} submitted`)}</span>
          <button className="icon-button" title={t('设置', 'Settings')} aria-label={t('设置', 'Settings')} onClick={() => void openSettings()}><Settings size={18} /></button>
        </div>
      </footer>
    </aside>
    <main className="application-main" id="application-main" tabIndex={-1} inert={dialogOpen || (overlayRail && drawerOpen)}>
      <header className="workspace-topbar">
        <button className="icon-button rail-toggle" ref={railToggle} aria-expanded={showRail} aria-controls="job-list"
          aria-label={t('切换岗位列表', 'Toggle job list')} title={t('切换岗位列表', 'Toggle job list')}
          onClick={() => overlayRail ? setDrawerOpen(!drawerOpen) : setRailHidden(!railHidden)}><PanelLeft size={20}/></button>
        {!job && <strong>{t('工作台', 'Workbench')}</strong>}
        {job && <>
          <div className="workbench-job-heading">
            <h1 title={job.title}>{job.title}</h1>
            <div className="job-meta">
              {job.company && <span title={job.company}>{job.company}</span>}
              {job.city && <span>{job.city}</span>}
              <span>{sourceName(job)}</span>
            </div>
          </div>
          <div className="job-heading-actions">
            {review && pack && review.id === pack.id && <dialog className="formal-review" ref={el => { if (el && !el.open) el.showModal(); }} onCancel={() => setReview(null)}>
              <header><strong>{pack.company} · {review.name}</strong><button disabled={submitting} onClick={() => setReview(null)}>返回修改</button></header>
              <img alt="待发送的正式 PDF 第 1 页" src={'data:image/png;base64,' + review.image} />
              <footer>确认后仅在 BOSS 索要附件时允许发送此版本。修改后需重新审核。
                <button className="workspace-primary" disabled={disabled || editorUnsaved} onClick={() => void formalPdf(pack, review.sha)}>确认可发送此 PDF</button></footer>
            </dialog>}
            {pack?.status === 'ready' && <button className="workspace-secondary request-changes" aria-label={t('定向修改', 'Request changes')} disabled={disabled}
              onClick={() => { setRevision(''); setModal('revision'); }}><Sparkles size={16}/><span>{t('定向修改', 'Request changes')}</span></button>}
            {pack && ['sent','needs_verification'].includes(pack.status) && (pack.resume_dirty || editorUnsaved) &&
              <button className="workspace-primary" disabled={disabled || !editorReady} onClick={() => void exportMaterials(false)}>{t('重新导出 PDF', 'Export PDF')}</button>}
            {pack?.status === 'ready' && (pack.resume_dirty || editorUnsaved) &&
              <button className="workspace-primary" disabled={disabled || !editorReady || !greeting.trim()} onClick={() => { setError(null); setModal('keyword-review'); }}>
                <ArrowDownToLine size={16}/>{t('确认并导出', 'Export')}</button>}
            {pack && !pack.resume_dirty && !editorUnsaved && <a className="workspace-primary" href={packageUrl(pack, 'pdf')} download>
              <ArrowDownToLine size={16}/>{t('下载 PDF', 'Download PDF')}</a>}
            <MoreActions label={t('更多岗位操作', 'More job actions')}>
              {pack && job.platform === 'boss' && pack.id === versions[0]?.id && !pack.resume_dirty && !editorUnsaved &&
                <button disabled={disabled || !editorReady} onClick={() => void formalPdf(pack)}>
                  <BadgeCheck size={16}/>{pack.pdf_approval ? '正式 PDF 已审核' : '审核正式 PDF'}</button>}
              {pack && <button disabled={disabled} onClick={() => { setRevision(''); setModal('regenerate'); }}>
                <RefreshCw size={16}/>{t('重新生成', 'Regenerate')}</button>}
              <button onClick={() => setAddingJob(true)}><Plus size={16}/>{t('添加 JD', 'Add job')}</button>
              <button className="destructive" disabled={disabled} onClick={() => { setError(null); setDeletingJob(true); }}>
                <Trash2 size={16}/>{t('删除当前岗位', 'Delete selected job')}</button>
            </MoreActions>
            {!singlePane && <button className="icon-button inspector-toggle" aria-controls="job-inspector" aria-expanded={showDetails}
              aria-label={t('切换岗位详情', 'Toggle inspector')} title={t('切换岗位详情', 'Toggle inspector')} onClick={() => setInspectorHidden(!inspectorHidden)}>
              <PanelRight size={20}/></button>}
          </div>
        </>}
      </header>
      {error && <div className="workspace-alert" role="alert"><CircleAlert size={17} /><span>{error}</span><button aria-label="关闭错误提示" onClick={() => setError(null)}><X size={16} /></button></div>}
      {notice && !dialogOpen && <div className="workspace-notice" role="status"><CircleCheck size={17}/>{notice}</div>}
      {bossApplyTask && activeTask(bossApplyTask) && !bossApplyTask.current_job_id &&
        <div className="workspace-progress working" role="status"><LoaderCircle className="spin" size={16} />{bossApplyTask.progress}</div>}
      {job ? <>
        {singlePane && <nav className="compact-panes" aria-label={t('工作区', 'Workspace')}>
          <button aria-pressed={!showDetails} onClick={() => setMobilePane('resume')}>{t('简历', 'Résumé')}</button>
          <button aria-pressed={showDetails} onClick={() => setMobilePane('details')}>{t('岗位与材料', 'Job and materials')}</button>
        </nav>}
        {(jobActive || active || pack?.status === 'needs_verification') && <div className={`workspace-progress ${jobActive ? 'working' : ''}`} role="status">
          {jobActive ? <LoaderCircle className="spin" size={16}/> : <CircleAlert size={16}/>}
          <span>{progressText}</span>{active && !jobActive && <small>其他岗位正在处理，可以继续操作当前岗位</small>}
        </div>}
        {failure && <div className="workspace-alert" role="alert"><CircleAlert size={17} /><span>{failure.error || '任务已中断，请重新准备材料。'}</span></div>}
        {!active && latestTask?.status === 'failed' && latestTask !== failure && <div className="workspace-alert" role="alert"><CircleAlert size={17} /><span>{latestTask.error}</span></div>}
        <div className="workbench-content">
          <section className="workbench-document" ref={documentArea} aria-label={t('简历编辑器', 'Résumé editor')}>
            {pack ? <article className="resume-card">
              <ResumeEditor key={`${pack.id}:${editorReload}`} ref={resumeEditor} packageId={pack.id} needsExport={!!pack.resume_dirty}
                onFindJob={findJob}
                readOnly={!!jobActive || !['ready','sent','needs_verification'].includes(pack.status)} onReady={setEditorReady} onUnsaved={setEditorUnsaved}
                statusLabel={pack.resume_dirty || editorUnsaved ? t('草稿', 'Draft') : pack.pdf_approval ? t('正式 PDF 已审核', 'PDF approved') : t('已导出', 'Exported')}
                downloads={<>
                  {pack.status === 'sent' && pack.delivery_original?.image && <a href={packageUrl(pack, 'original_image')} download>下载原投递 PNG</a>}
                  {!pack.resume_dirty && !editorUnsaved && <a href={packageUrl(pack, 'image')} download aria-label={t('下载 PNG', 'Download PNG')} title={t('下载 PNG', 'Download PNG')}><ImageDown size={16}/><span>PNG</span></a>}
                </>}
                onSaved={() => void refresh().catch(reason => setError((reason as Error).message))} />
            </article> : <article className="preparation-card">
              <DocumentArtwork/>
              <h2>{t('为这个岗位准备简历', 'Prepare a tailored résumé')}</h2>
              <p>{t('根据岗位要求，从项目档案中挑选相关经历。', 'Select relevant experience from your project records.')}</p>
              {!jobActive && websiteProjectsOption}
              <button className="workspace-primary" disabled={disabled} onClick={() => void submit('prepare', { job_ids: [job.id] })}>
                <Sparkles size={16}/>{t('生成定制简历', 'Generate résumé')}</button>
            </article>}
          </section>
          <aside className="workbench-inspector" id="job-inspector" aria-label={t('岗位与材料', 'Job and materials')}>
            <nav className="workbench-tabs" aria-label={t('岗位详情', 'Job details')}>
              {inspectorTabs.map(([id, zh, en, shortZh, shortEn, Icon]) =>
                <button key={id} type="button" aria-label={t(zh, en)} title={t(zh, en)} aria-pressed={panel === id}
                  disabled={id !== 'jd' && id !== 'application' && !pack} onClick={() => setPanel(id)}>
                  <Icon size={18} strokeWidth={panel === id ? 2 : 1.7}/><span>{t(shortZh, shortEn)}</span></button>)}
            </nav>
            <div className="inspector-body" ref={inspectorArea}>
            {panel === 'jd' && <article className="workspace-card analysis-card workbench-side-card">
              <div className="card-heading"><h2>{t('岗位描述', 'Job description')}</h2><button className="icon-button" title={t('展开', 'Expand')} aria-label={t('展开', 'Expand')} onClick={() => setModal('jd')}><Maximize2 size={16}/></button></div>
              {!needsAnalysis && (job.match.reason || job.match.evidence || !!job.match.requirements?.length) &&
                <section className="analysis-summary">
                  <h3><Sparkles size={16}/>{t('岗位分析', 'Job analysis')}</h3>
                  {job.match.reason && <p>{job.match.reason}</p>}
                  {(job.match.evidence || !!job.match.requirements?.length) && <details key={job.id}>
                    <summary>{t('查看分析依据与要求', 'Show evidence and requirements')}</summary>
                    {job.match.evidence && <p>{job.match.evidence}</p>}
                    {!!job.match.requirements?.length && <ul>{job.match.requirements.map((item, index) =>
                      <li key={index}><strong>{item.kind}</strong> · {item.requirement}</li>)}</ul>}
                  </details>}
                </section>}
              <div className="analysis-actions">
                <button className="workspace-secondary" disabled={disabled} onClick={() => void submit('analyze', { job_ids: [job.id] })}>
                  {needsAnalysis ? <Sparkles size={15}/> : <RefreshCw size={15}/>}
                  {needsAnalysis ? t('分析 JD', 'Analyze job description') : t('重新分析 JD', 'Reanalyze job description')}
                </button>
                {singlePane && !pack && <button className="workspace-primary" onClick={() => setMobilePane('resume')}>{t('准备简历', 'Prepare résumé')}<ArrowRight size={15}/></button>}
              </div>
              {job.structure_pending && <div>
                <p>{structureTask && activeTask(structureTask) ? t('原文已保存，正在后台拆解字段。', 'Original saved. Extracting fields in the background.')
                  : t('原文已保存，仍可使用。', 'The saved original is available.')}</p>
                {structureTask?.error && <p role="alert">{structureTask.error}</p>}
                {!(structureTask && activeTask(structureTask)) && <button className="workspace-secondary" disabled={disabled}
                  onClick={() => void submit(`jobs/${job.id}/structure`)}>{t('重试字段拆解', 'Retry field extraction')}</button>}
              </div>}
              {job.structure_pending === false && <details><summary>{t('结构化字段', 'Extracted fields')}</summary>
                {jdSections.map(([key, zh, en]) => job.fields?.[key] && <section key={key}>
                  <h3>{t(zh, en)}</h3><pre className="workbench-jd">{job.fields[key]}</pre>
                </section>)}
              </details>}
              <pre className="workbench-jd">{job.description}</pre>
            </article>}
            {panel === 'ats' && pack && modal !== 'keyword-review' && <ResumeScore key={pack.id} packageId={pack.id} revision={pack.editor_revision || 0} unsaved={editorUnsaved}
              description={job.description} onKeyword={word => resumeEditor.current?.highlight(word)}
              editable={pack.status === 'ready' && editorReady && !disabled} savedReviews={pack.keyword_reviews}
              onReviewSaved={() => void refresh().catch(reason => setError((reason as Error).message))}
              onApplyKeywords={applyKeywords} />}
            {panel === 'pdf' && pack && <PdfCheck key={pack.id} packageId={pack.id} pending={!!pack.resume_dirty || editorUnsaved} />}
            {panel === 'versions' && pack && <article className="workspace-card workbench-side-card">
              <label className="resume-version">{t('简历版本', 'Résumé version')}<select aria-label={t('简历版本', 'Résumé version')} disabled={disabled}
                value={pack.id} onChange={event => void selectVersion(event.target.value)}>{versions.map((item, index) =>
                  <option key={item.id} value={item.id}>{index === 0 ? t('最新 · ', 'Latest · ') : ''}{dateTime(item.created_at)} · {stateLabel(item)}</option>)}</select></label>
              <VersionChanges key={pack.id} packageId={pack.id} revision={pack.editor_revision || 0}
                onRestore={pack.status === 'ready' && editorReady && !disabled ? (from, to) => resumeEditor.current?.restoreText(from, to) : undefined} />
            </article>}
            {panel === 'materials' && pack && <>
              <article className="workspace-card greeting-card">
                <div className="card-heading"><h2>{t('打招呼语', 'Recruiter message')}</h2>
                  <button className="text-button" disabled={!greeting.trim()} onClick={() => void copyGreeting()}>
                    <Copy size={15}/>{t('复制', 'Copy')}
                  </button>
                </div>
                <textarea aria-label={t('打招呼语', 'Recruiter message')} maxLength={500} value={greeting} readOnly={pack.status !== 'ready' || !!jobActive} onChange={event => setGreeting(event.target.value)} />
                <footer className="greeting-footer"><span role="status">{greeting !== pack.greeting ? t('尚未保存', 'Unsaved') : t('已保存', 'Saved')} · {greeting.length}/500</span>
                  {pack.status === 'ready' && <div className="greeting-actions">
                    <button disabled={disabled} onClick={() => void applyGreetingTemplate()}>{t('套用模板', 'Use template')}</button>
                    <button disabled={disabled || !greeting.trim() || greeting === pack.greeting} onClick={() => void saveGreeting()}>{t('保存修改', 'Save changes')}</button>
                  </div>}</footer>
              </article>
              <SupplementCards key={'supplements-' + pack.id} pack={pack} unsaved={editorUnsaved} disabled={disabled || !editorReady} action={jobActive?.action} onGenerate={kind => void generateSupplement(kind)} />
              <WebsiteProjectsCard key={pack.id} packageId={pack.id} projects={pack.website_projects}
                stale={!!pack.website_projects && (editorUnsaved || pack.website_projects_revision !== (pack.editor_revision || 0))}
                disabled={disabled || !editorReady} generating={jobActive?.action === 'website_projects'} onGenerate={() => void generateWebsiteProjects()} />
            </>}
            {panel === 'application' && <article className="workspace-card submission-card workbench-side-card">
              <div className="card-heading">
                <h2>{t('申请状态', 'Application status')}</h2>
                {job.url && <a className="text-button" href={job.url} target="_blank" rel="noreferrer">
                  {t('打开招聘链接', 'Open listing')}<ExternalLink size={14}/>
                </a>}
              </div>
              <section className="submission-state" data-sent={hasReceipt || !!job.manual_sent_at}>
                {hasReceipt || job.manual_sent_at ? <CircleCheck size={22}/> : pack?.status === 'needs_verification' ? <CircleAlert size={22}/> : <Send size={21}/>}
                <div><h3>{hasReceipt ? t('已投递 · 平台已确认', 'Submitted · Confirmed by platform') :
                  job.manual_sent_at ? t('已投递 · 手动标记', 'Submitted · Manually marked') :
                  pack?.status === 'ready' ? pack.resume_dirty || editorUnsaved ? t('待确认', 'Pending review') : t('材料已就绪', 'Materials ready') : jobState(job, pack, false)}</h3>
                  <p>{sourceName(job)}{job.company && ' · ' + job.company}</p>
                </div>
              </section>
              {shixiseng && !hasReceipt && !job.manual_sent_at && <>
                <p>实习僧将替换账号中的中文附件，并随附在线简历。工作台会回下载核对最新版 PDF 后再提交。</p>
                <button className="workspace-secondary" disabled={disabled || browserBusy} onClick={() => void openSxs()}>打开实习僧登录</button>
                {sxsPending ? <button className="workspace-secondary" disabled={disabled || browserBusy} onClick={() => void submit('verify', { package_ids: [sxsPending.id] })}>核实发送结果（不重发）</button> :
                  sxsLatest && pack?.id === sxsLatest.id && pack.status === 'ready' && !pack.resume_dirty && !pack.preview_only && !editorUnsaved ?
                    <button className="workspace-primary" disabled={disabled || browserBusy} onClick={() => void submit('send', { package_ids: [pack.id] })}>核对并投递最新版 PDF</button> :
                    <p>请先选择最新版简历，保存并导出 PDF。</p>}
              </>}
              {!shixiseng && pack?.status === 'needs_verification' && <button className="workspace-secondary" disabled={disabled} onClick={() => void submit('verify', { package_ids: [pack.id] })}>{t('核实发送结果', 'Verify delivery')}</button>}
              {pack?.status === 'ready' && canDeliver && !hasReceipt && !job.manual_sent_at && <>
                <p>{!snapshot?.configured ? t('尚未连接招聘服务。你可以下载简历、复制打招呼语，前往招聘平台手动投递。', 'No recruiting service connected. Download your résumé and copy the message to apply manually.') :
                  pack.resume_dirty || editorUnsaved ? t('请先确认修改并重新导出简历。', 'Review your changes and export the résumé first.') :
                  bundled && jobPlatform !== 'boss' ? t('该平台可搜索岗位，请下载简历后前往平台申请。', 'Search only. Download your résumé to apply on the platform.') :
                  jobConnection?.message || t('投递前请先检查平台登录状态。', 'Check your platform login before submitting.')}</p>
                <div className="submission-actions">
                  <button className="workspace-secondary" disabled={disabled || browserDisabled} onClick={() => void checkConnection(jobPlatform)}>{t('检查登录状态', 'Check login')}</button>
                  <button className="workspace-primary" disabled={disabled || browserDisabled || pack.resume_dirty || editorUnsaved || !jobConnection?.loggedIn || !jobConnection?.canSubmit || !greeting.trim()} onClick={() => void send()}>{t('确认并投递', 'Confirm and submit')}</button>
                </div>
              </>}
              {(!hasReceipt || job.manual_sent_at) && <label className="manual-delivery-option">
                <input type="checkbox" checked={!!job.manual_sent_at} disabled={disabled}
                  onChange={event => void setManualDelivery(event.target.checked)} />
                {t('手动标记为已投递', 'Manually mark as submitted')}
              </label>}
            </article>}
            </div>
          </aside>
        </div>
      </> : <section className="workspace-welcome">
        {snapshot ? <>
          <DocumentArtwork/>
          <h1>{t('添加第一个岗位', 'Add your first job')}</h1>
          <p>{t('粘贴岗位描述、导入文件或添加招聘链接，开始准备简历。', 'Paste a job description, import a file or add a link to get started.')}</p>
          <div className="welcome-actions">
            <button className="workspace-primary" disabled={disabled} onClick={() => setAddingJob(true)}><Plus size={17}/>{t('添加 JD', 'Add job')}</button>
            {snapshot.configured ? <button className="workspace-secondary" onClick={() => setModal('search')}><Search size={16}/>{t('搜索岗位', 'Find jobs')}</button> :
              <button className="workspace-secondary" onClick={() => void openSettings()}><Settings size={16}/>{t('设置模型', 'Model settings')}</button>}
          </div>
        </> : <div className="workspace-progress" role="status"><LoaderCircle className="spin" size={18}/>{t('正在读取岗位…', 'Loading jobs…')}</div>}
        {active && <div className="workspace-progress" role="status"><LoaderCircle className="spin" size={16}/>{active.progress}</div>}
        {latestTask?.error && <div className="workspace-alert" role="alert">{latestTask.error}</div>}
      </section>}
    </main>
    {modal && <div className="workspace-modal-backdrop" onClick={event => { if (event.target === event.currentTarget && !(modal === 'keyword-review' && submitting)) setModal(null); }}><section className={`workspace-modal ${modal === 'jd' || modal === 'keyword-review' ? 'jd-modal' : ''}`} role="dialog" aria-modal="true" aria-labelledby="workspace-dialog-title"><header><h2 id="workspace-dialog-title">{modal === 'batch' ? 'BOSS 批量投递' : modal === 'attachments' ? t('BOSS 附件简历', 'BOSS attachments') : modal === 'favorites' ? t('导入 BOSS 收藏', 'Import BOSS favorites') : modal === 'search' ? '寻找新的岗位' : modal === 'settings' ? '平台与设置' : modal === 'revision' ? '修改定制材料' : modal === 'regenerate' ? '重新生成简历' : modal === 'keyword-review' ? t('导出前的关键词参考', 'Keyword reference before export') : '完整岗位说明'}</h2><button autoFocus aria-label="关闭窗口" disabled={modal === 'keyword-review' && submitting} onClick={() => setModal(null)}><X size={20} /></button></header>
      {modal === 'keyword-review' && job && pack && <ResumeScore key={pack.id} packageId={pack.id} revision={pack.editor_revision || 0} unsaved={editorUnsaved}
        description={job.description} onKeyword={word => resumeEditor.current?.highlight(word)}
        editable={pack.status === 'ready' && editorReady && !disabled} savedReviews={pack.keyword_reviews}
        onReviewSaved={() => void refresh().catch(reason => setError((reason as Error).message))}
        onApplyKeywords={applyKeywords}
        exporting={submitting} onConfirmExport={() => void exportMaterials(true)} />}
      {modal === 'batch' && <div className="attachment-review batch-review">
        <p className="batch-explanation">优先发送 PDF，附件不可用或已满时改发 PNG。确认简历发出后，再发对应的招呼语。上传的 PDF 会保留在 BOSS 附件栏。</p>
        {bundled && !connection.boss?.loggedIn && <>
          <p role="status">投递前，请先在独立浏览器中登录 BOSS 直聘，确认平台自动招呼设置，再检查登录状态。</p>
          <div className="settings-buttons">
            <button className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit('login?platform=boss')}>打开登录浏览器</button>
            <button className="workspace-secondary" disabled={browserDisabled} onClick={() => void checkConnection('boss')}>检查登录状态</button>
          </div>
        </>}
        {lastBatch && <details><summary>上批已投递 {lastBatch.items.filter(row => row.status === 'sent').length}，未完成 {lastBatch.items.filter(row => row.status !== 'sent').length}，未执行 {lastBatch.remaining}</summary>
          {lastBatch.items.map(row => {
            const p = packages.find(x => x.id === row.id);
            return <p key={row.id}>{p?.company} · {p?.title} — {row.error || (p?.receipt?.pdf_sent ? 'PDF 与文字已发送' : '图片与文字已发送')}</p>;
          })}</details>}
        <div className="batch-toolbar">
          <strong aria-live="polite">已选 {batchIds.length} / {batchRows.length} 个岗位</strong>
          <button disabled={!batchRows.length} onClick={() => setBatch(Object.fromEntries(batchRows.slice(0,100).map(r => [r.current.id, r.approval])))}>{batchRows.length > 100 ? '选前 100 项' : '全选'}</button>
          <button onClick={() => setBatch({})}>清空</button>
        </div>
        {!batchRows.length && <p>暂无可投递岗位。请检查筛选条件，确认已导出简历并保存招呼语。</p>}
        <div className="batch-list">
          {batchRows.map(({current, approval}) => <div key={current.id} className="batch-item">
            <div className="batch-item-heading">
              <label><input type="checkbox" checked={!!batch[current.id]} disabled={!batch[current.id] && batchIds.length >= 100}
                onChange={e => { const next = {...batch}; if (e.target.checked) next[current.id] = approval; else delete next[current.id]; setBatch(next); }} />
                <span>{[current.company, current.title].filter(Boolean).join(' · ')}</span>
              </label>
              {current.pdf_approval ? <small><Check size={14}/>正式 PDF 已审核</small> :
                <a href={packageUrl(current, 'pdf')} download aria-label={`下载${current.title}的导出 PDF`}><FileText size={15}/>查看 PDF</a>}
            </div>
            <p>{current.greeting}</p>
          </div>)}
        </div>
        {batchIds.length > 0 && !batchReady && <p>材料有变化，请重新选择。</p>}
        {error && <p role="alert">{error}</p>}
        <footer className="batch-footer">
          <span>{snapshot?.configured ? '确认后将逐一联系招聘者。' : '尚未连接招聘服务，当前只可预览。'}</span>
          <button className="workspace-primary" disabled={!snapshot?.configured || submitting || browserBusy || !batchReady || (bundled && !connection.boss?.loggedIn)}
            onClick={() => void submit('boss-batch', {package_ids: batchIds, boss_batch: batch})}>确认并投递 {batchIds.length} 个岗位</button>
        </footer>
      </div>}
      {modal === 'attachments' && <div className="attachment-review">
        <p>检查近期聊天中的附件请求，按公司和岗位匹配最新版已确认简历。聊天已发送、匹配不唯一或回执待核实的会跳过。</p>
        <p>{bundled ? '内置服务不会删除或替换已有附件。附件栏满时，请先自行整理。' : '附件满 3 份时，只轮换工作台已核验并留有本地副本的文件。'}</p>
        <p role="status">{connection.boss?.message || '正在检查 BOSS 登录状态…'}</p>
        <div className="settings-buttons">
          <button className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit('login?platform=boss')}>打开登录浏览器</button>
          <button className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit('attachments?send=false')}>仅检查</button>
          <button className="workspace-primary" disabled={browserDisabled || editorUnsaved} onClick={() => void submit('attachments?send=true')}>检查并发送已审核附件</button>
        </div>
        <label><input type="checkbox" checked={!!snapshot?.attachment_monitor} disabled={submitting}
          onChange={event => void submit('attachments/monitor?enabled=' + event.target.checked)} /> 登录后每 15 分钟检查并自动发送匹配附件</label>
        {error && <p role="alert">{error}</p>}
        {attachmentTask && <p role="status">{new Date(attachmentTask.created_at).toLocaleString()} · {attachmentTask.error || (report ? `检查了 ${report.scanned} 个会话` : attachmentTask.progress)}</p>}
        {report && (report.items.length ? <ul>{report.items.map((item, index) =>
          <li key={index}>{item.contact} · {item.title}<br />{item.filename && <small>{item.filename}<br /></small>}<strong>{item.message}</strong></li>
        )}</ul> : <p>未发现附件请求。</p>)}
      </div>}
      {modal === 'favorites' && <form onSubmit={event => { event.preventDefault(); void submit('imports/boss-favorites', { pages: favoritePages }); }}>
        <p>{t('从「感兴趣」的职位收藏第一页开始读取，已有岗位会跳过。', 'Read saved jobs from the first page and skip jobs already in the workbench.')}</p>
        <label>{t('导入前几页', 'Pages to import')}<input type="number" min={1} step={1} required value={favoritePages || ''} onChange={event => setFavoritePages(Number(event.target.value))} /></label>
        <p role="status">{connection.boss?.message || t('正在检查 BOSS 登录状态…', 'Checking BOSS login…')}</p>
        <div className="settings-buttons"><button type="button" className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit('login?platform=boss')}>{t('打开登录浏览器', 'Open login browser')}</button><button type="button" className="workspace-secondary" disabled={browserDisabled} onClick={() => void checkConnection('boss')}>{t('检查登录状态', 'Check login')}</button></div>
        {favoritesTask && <p role={favoritesTask.error ? 'alert' : 'status'}>{favoritesSummary || favoritesTask.error || favoritesTask.progress}</p>}
        {!!favoritesResult?.failures.length && <ul>{favoritesResult.failures.map((item, index) => <li key={index}>{t(`第 ${item.page} 页`, `Page ${item.page}`)} · {item.message}</li>)}</ul>}
        <button className="workspace-primary" disabled={browserDisabled || !Number.isSafeInteger(favoritePages) || favoritePages < 1} type="submit">{t('开始导入', 'Import jobs')}</button>
      </form>}
      {modal === 'search' && <form onSubmit={event => { event.preventDefault(); void submit('search', { platform, keywords: keywords.split(/[,，]/).map(value => value.trim()).filter(Boolean), limit, prepare, import_only: bundled && !analyzeSearch && !prepare, include_website_projects: includeWebsiteProjects }); }}>
        <label>招聘平台<select value={platform} onChange={event => setPlatform(event.target.value as Platform)}>{Object.entries(platformNames).map(([value, name]) => <option value={value} key={value}>{name}</option>)}</select></label>
        <div className="settings-account"><BriefcaseBusiness size={22} /><div><strong>{platformNames[platform]}</strong><p role="status">{connection[platform]?.message || '正在检查登录状态…'}</p></div></div>
        <div className="settings-buttons"><button type="button" className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit(`login?platform=${platform}`)}>打开登录浏览器</button><button type="button" className="workspace-secondary" disabled={browserDisabled} onClick={() => void checkConnection(platform)}>检查登录状态</button></div>
        <label>岗位关键词<input value={keywords} onChange={event => setKeywords(event.target.value)} placeholder="使用逗号分隔多个关键词" /></label>
        <div className="search-options"><label>读取岗位数量<input type="number" min={1} max={100} value={limit} onChange={event => setLimit(Number(event.target.value))} /></label><span><MapPin size={15} />北京 · 实习</span></div>
        {bundled && <label className="checkbox-label"><input type="checkbox" checked={analyzeSearch || prepare} disabled={prepare} onChange={event => setAnalyzeSearch(event.target.checked)} />用 AI 分析 JD</label>}
        <label className="checkbox-label"><input type="checkbox" checked={prepare} onChange={event => setPrepare(event.target.checked)} />搜索后自动准备已导入岗位的材料</label>
        <p>{bundled && !analyzeSearch && !prepare ? '当前只导入岗位，不调用模型。稍后可在岗位列表中选择需要分析的 JD。' : '将使用已配置的模型和个人资料逐岗分析，不会自动发送。'}</p>
        {prepare && websiteProjectsOption}
        <button className="workspace-primary" disabled={browserDisabled || !keywords.trim() || !connection[platform]?.loggedIn} type="submit"><Search size={16} />搜索岗位</button>
      </form>}
      {modal === 'settings' && <div className="workspace-settings">
        <label>招聘平台<select value={platform} onChange={event => setPlatform(event.target.value as Platform)}>
          {Object.entries(platformNames).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select></label>
        <div className="settings-account">
          <BriefcaseBusiness size={22} />
          <div><strong>{platformNames[platform]}</strong><p>{connection[platform]?.message || '尚未检查登录状态'}</p></div>
        </div>
        <div className="settings-buttons">
          <button className="workspace-secondary" disabled={browserDisabled} onClick={() => void submit(`login?platform=${platform}`)}>打开登录浏览器</button>
          <button className="workspace-primary" disabled={browserDisabled} onClick={() => void checkConnection(platform)}>检查登录状态</button>
        </div>
        {bundled ? <>
          <p>在独立浏览器里登录自己的账号，再回来检查登录状态。登录资料只保存在本机。关闭工作台后，下次需重新打开登录浏览器。</p>
          <p>{platform === 'boss' ? '批量投递前，请检查平台自动打招呼设置，避免先发出默认消息。' :
            platform === 'shixiseng' ? '实习僧搜索和附件投递使用独立窗口。投递前请在岗位页登录并核对简历。' :
            '内置服务支持搜索该平台的岗位。请下载材料后前往平台申请。'}</p>
        </> : snapshot?.configured && <p>在浏览器中完成平台登录，再返回这里检查登录状态。</p>}
      </div>}
      {modal === 'jd' && job && <div className="full-jd"><h3>{job.company} · {job.title}</h3><p>{job.description}</p>{job.url && <a className="workspace-secondary" href={job.url} target="_blank" rel="noreferrer">查看招聘平台原文<ExternalLink size={14} /></a>}</div>}
      {modal === 'revision' && job && <form onSubmit={event => { event.preventDefault(); void submit('prepare', { job_ids: [job.id], revision, base_package_id: pack?.id }); }}><label>希望怎样修改<textarea value={revision} onChange={event => setRevision(event.target.value)} placeholder="例如：增加科研工具项目的篇幅，突出检索和引用核验。" maxLength={4000} rows={6} /></label>{websiteProjectsOption}<p>根据修改要求重新生成并检查材料，完成后显示新的简历。</p><button className="workspace-primary" disabled={disabled || !revision.trim()} type="submit">重新生成材料<ArrowRight size={16} /></button></form>}
      {modal === 'regenerate' && job && <form onSubmit={event => { event.preventDefault(); void submit('prepare', { job_ids: [job.id], revision, fresh: true }); }}><label>生成要求（选填）<textarea aria-label="生成要求（选填）" value={revision} onChange={event => setRevision(event.target.value)} placeholder="可以留空，也可以指定项目、重点或表达方式。" maxLength={4000} rows={5} /></label>{websiteProjectsOption}<p>根据完整 JD 和最新个人资料重新选择项目并编写简历，原有版本和手动修改会保留。</p><button className="workspace-primary" disabled={disabled} type="submit">开始重新生成<ArrowRight size={16} /></button></form>}
      {error && <p className="modal-error" role="alert">{error}</p>}
    </section></div>}
    {deletingJob && job && <div className="workspace-modal-backdrop"
      onKeyDown={event => { if (!submitting && event.key === 'Escape') setDeletingJob(false); }}>
      <section className="workspace-modal delete-dialog" role="dialog" aria-modal="true" aria-labelledby="delete-job-title">
        <header><h2 id="delete-job-title">删除岗位</h2>
          <button disabled={submitting} aria-label="关闭删除窗口" onClick={() => setDeletingJob(false)}><X size={20}/></button>
        </header>
        <p>确认删除「{job.company} · {job.title}」？岗位将从列表移除，岗位原文、申请材料和投递记录会保留。</p>
        <div className="settings-buttons">
          <button autoFocus className="workspace-secondary" disabled={submitting} onClick={() => setDeletingJob(false)}>取消</button>
          <button className="workspace-primary" disabled={submitting || !!jobActive} onClick={() => void deleteJob()}>{submitting ? '正在删除…' : '确认删除'}</button>
        </div>
        {error && <p role="alert">{error}</p>}
      </section>
    </div>}
    {addingJob && <AddJobDialog onClose={() => setAddingJob(false)} onSaved={onJobSaved} onApplyStarted={taskId => {
      setAddingJob(false); setBossApplyTaskId(taskId); setFilter('全部岗位'); setCompanyFilter('all'); setQuery(''); setVersionId('');
      void refresh().catch(reason => setError((reason as Error).message));
    }} />}
  </div>;
}
