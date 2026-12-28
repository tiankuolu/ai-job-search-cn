import { useEffect, useState } from 'react';
import { ArrowDownToLine, Check, FileCheck2, LoaderCircle, RefreshCw } from 'lucide-react';
import { api } from '../types';
import { useLanguage } from '../language';

const labels: Record<string, [string, string]> = {
  keyword_match: ['关键词匹配', 'Keyword match'], skills_coverage: ['技能覆盖', 'Skills coverage'],
  title_match: ['岗位标题', 'Job title'], section_completeness: ['章节完整性', 'Section completeness'],
  date_consistency: ['日期一致性', 'Date consistency'],
};
type Score = {
  overall_score: number;
  sub_scores: Record<string, number | null>;
  matched_keywords: { keyword: string; locations: string[] }[];
  missing_keywords: string[];
  injectable_keywords: string[];
  recommendations: string[];
};
type Change = { added: string[]; removed: string[] };
type Check = { pages: number; characters: number; has_email: boolean; has_phone: boolean;
  headings: { label: string; found: boolean }[]; section_order: boolean; text: string };
export type KeywordReview = { experience: boolean; evidence: string };
type Placement = { keyword: string; suggested: string; options: { target: string; label: string; facts: string[] }[] };

function splitTerm(text = '', term: string) {
  if (!term) return [text];
  const parts = [];
  const search = text.toLowerCase();
  let start = 0;
  for (let index = search.indexOf(term.toLowerCase()); index >= 0; index = search.indexOf(term.toLowerCase(), start)) {
    parts.push(text.slice(start, index), text.slice(index, index + term.length));
    start = index + term.length;
  }
  return [...parts, text.slice(start)];
}

export default function ResumeScore({ packageId, revision, unsaved, description, onKeyword, editable,
  savedReviews, onReviewSaved, onApplyKeywords, onConfirmExport, exporting }: {
  packageId: string; revision: number; unsaved: boolean; description: string; onKeyword: (word: string) => void;
  editable: boolean; savedReviews?: Record<string, KeywordReview>; onReviewSaved: () => void;
  onApplyKeywords: (revision: number, placements: Record<string, string>) => Promise<void>;
  onConfirmExport?: () => void; exporting?: boolean;
}) {
  const t = useLanguage();
  const [score, setScore] = useState<Score | null>(null);
  const [scoreRevision, setScoreRevision] = useState<number | null>(null);
  const [term, setTerm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [reviews, setReviews] = useState(savedReviews || {});
  const [evidence, setEvidence] = useState('');
  const [placementPlan, setPlacementPlan] = useState<{ revision: number; items: Placement[] } | null>(null);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const path = '/delivery/packages/' + packageId + '/ats';
  const unmatched = score ? [...score.injectable_keywords, ...score.missing_keywords] : [];
  const remaining = unmatched.filter(word => !Object.hasOwn(reviews, word)).length;
  const review = Object.hasOwn(reviews, term) ? reviews[term] : undefined;

  useEffect(() => {
    const controller = new AbortController();
    setError('');
    api<Score>(path, { signal: controller.signal }).then(result => {
      setScore(result);
      setScoreRevision(revision);
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) setError(reason.message);
    });
    return () => controller.abort();
  }, [path, revision]);

  useEffect(() => {
    const controller = new AbortController();
    setPlacementPlan(null);
    if (editable && Object.values(reviews).some(item => item.experience)) {
      api<{ revision: number; items: Placement[] }>(`/delivery/packages/${packageId}/keyword-placements`,
        { signal: controller.signal }).then(result => {
        if (!controller.signal.aborted) setPlacementPlan(result);
      }).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message); });
    }
    return () => controller.abort();
  }, [packageId, revision, reviews, editable]);

  const proposed = placementPlan?.revision === revision ? placementPlan.items : [];
  const placementFor = (item: Placement) =>
    choices[item.keyword] === '' || item.options.some(option => option.target === choices[item.keyword])
      ? choices[item.keyword] : item.suggested;
  const selected = Object.fromEntries(proposed.map(item => [item.keyword, placementFor(item)]).filter(([, value]) => value));

  async function applyKeywords() {
    setBusy(true); setError('');
    try { await onApplyKeywords(revision, selected); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }

  async function recalculate() {
    setBusy(true);
    setError('');
    try { setScore(await api<Score>(path, { method: 'POST' })); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }

  function select(word: string) {
    const next = word === term ? '' : word;
    setTerm(next);
    setEvidence(Object.hasOwn(reviews, next) ? reviews[next].evidence : '');
    onKeyword(next);
  }

  async function confirmExperience(experience: boolean) {
    setBusy(true);
    setError('');
    try {
      const saved = await api<KeywordReview>('/delivery/packages/' + packageId + '/keyword-review', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ keyword: term, experience, evidence: experience ? evidence : '', revision }),
      });
      setReviews(current => ({ ...current, [term]: saved }));
      setEvidence(saved.evidence);
      onReviewSaved();
    } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }

  function keywords(terms: string[]) {
    return <div className="ats-keywords">{terms.map(word => <button key={word} aria-pressed={term === word}
      disabled={busy} onClick={() => select(word)}>{word}{unmatched.includes(word) && Object.hasOwn(reviews, word) &&
        <small className="keyword-decision"> · {reviews[word].experience ? t('已确认', 'Confirmed') : t('暂无', 'No experience')}</small>}</button>)}</div>;
  }

  return <article className={onConfirmExport ? 'workspace-card ats-card export-review' : 'workspace-card ats-card'}>
    <div className="score-overview">
      <div className="score-gauge" aria-label={t('ATS 得分', 'ATS score')}>
        <svg width="90" height="90" viewBox="0 0 90 90" aria-hidden="true">
          <circle cx="45" cy="45" r="40" stroke="var(--track)" fill="none" strokeWidth="6"/>
          <circle cx="45" cy="45" r="40" stroke="currentColor" pathLength="100" fill="none" strokeWidth="6"
            strokeLinecap="round" strokeDasharray="100" strokeDashoffset={100 - (score?.overall_score ?? 0)} transform="rotate(-90 45 45)"/>
        </svg>
        <strong>{score?.overall_score ?? '—'}</strong><span>/ 100</span>
      </div>
      <div>
        <h2>{t('ATS 评分', 'ATS score')}</h2>
        {score && <p>{t('已匹配 ' + score.matched_keywords.length + ' 个关键词', score.matched_keywords.length + ' matched keywords')}</p>}
        {!onConfirmExport && <button className="text-button" disabled={busy || unsaved} onClick={() => void recalculate()}>
          <RefreshCw size={13} className={busy ? 'spin' : ''}/>{t('重新评分', 'Recalculate')}</button>}
      </div>
    </div>
    {onConfirmExport && <p>{t('关键词仅供参考，可以补充有依据的经历，也可以直接导出。', 'Keyword review is optional. Add relevant experience or export directly.')}</p>}
    {unsaved && <p>{t('请先保存修改。', 'Save your changes first.')}</p>}
    {!error && onConfirmExport && scoreRevision !== revision && <p role="status">{t('正在核对当前简历中的关键词…', 'Checking keywords in the current draft…')}</p>}
    {error && <p role="alert">{error}</p>}
    {score && <>
      {!onConfirmExport && <dl className="score-metrics">{Object.entries(score.sub_scores).map(([key, value]) =>
        <div key={key}><dt>{labels[key] ? t(...labels[key]) : key}</dt>
          <dd>{value !== null && <meter aria-hidden="true" min={0} max={100} value={value}/>}<span>{value ?? t('不适用', 'N/A')}</span></dd>
        </div>)}</dl>}
      {score.matched_keywords.length > 0 && <details open={!onConfirmExport}><summary>{t('已命中', 'Matched')} · {score.matched_keywords.length}</summary>
        {keywords(score.matched_keywords.map(item => item.keyword))}</details>}
      {!!unmatched.length && <section className="keyword-review" aria-label={t('关键词确认', 'Keyword review')}>
        <h3>{t('关键词确认', 'Keyword review')} <small>{unmatched.length - remaining} / {unmatched.length}</small></h3>
        <p>{t('点击未命中的关键词，确认你是否有相关经验。分数按简历正文计算。', 'Select a missing term and confirm your experience. The score uses résumé text.')}</p>
        {!!score.injectable_keywords.length && <><strong>{t('档案中有相关证据', 'Evidence in profile')}</strong>{keywords(score.injectable_keywords)}</>}
        {!!score.missing_keywords.length && <><strong>{t('其他缺失项', 'Other missing terms')}</strong>{keywords(score.missing_keywords)}</>}
        {unmatched.includes(term) && <div className="keyword-review-detail">
          <strong>{term}</strong>
          <div className="settings-buttons">
            <button type="button" className="workspace-secondary" aria-pressed={review?.experience === true}
              disabled={!editable || unsaved || busy} onClick={() => void confirmExperience(true)}>{t('有相关经验', 'I have experience')}</button>
            <button type="button" className="workspace-secondary" aria-pressed={review?.experience === false}
              disabled={!editable || unsaved || busy} onClick={() => void confirmExperience(false)}>{t('暂无相关经验', 'No relevant experience')}</button>
          </div>
          {review?.experience && <div className="keyword-review-evidence">
            <label>{t('写下你做过的事', 'Describe what you did')}
              <textarea rows={3} maxLength={500} value={evidence} disabled={!editable || busy}
                onChange={event => setEvidence(event.target.value)}
                placeholder={t('例如在哪个项目使用、你负责什么。', 'Which project, and what did you do?')} />
            </label>
            <div className="settings-buttons">
              <button type="button" className="workspace-secondary" disabled={!editable || unsaved || busy || evidence.trim() === review.evidence}
                onClick={() => void confirmExperience(true)}>{t('保存经历', 'Save experience')}</button>
            </div>
          </div>}
          {review?.experience === false && <p role="status">{t('已记录，保留为未匹配项。', 'Recorded as unmatched.')}</p>}
        </div>}
      </section>}
      {proposed.length > 0 && <section className="keyword-review keyword-placement" aria-label={t('关键词归属', 'Keyword placement')}>
        <h3>{t('关键词归属', 'Keyword placement')}</h3>
        <p>{t('核对建议位置，可改选或暂不写入。应用后返回简历预览。', 'Review the suggested placement or skip an item. Apply to return to the draft.')}</p>
        {proposed.map(item => <label key={item.keyword}>
          <span>{item.keyword}</span>
          <select aria-label={t(`${item.keyword} 的归属`, `Placement for ${item.keyword}`)}
            value={placementFor(item)} disabled={busy || !editable}
            onChange={event => setChoices(current => ({ ...current, [item.keyword]: event.target.value }))}>
            {item.options.map(option => <option key={option.target} value={option.target}>{option.label}</option>)}
            <option value="">{t('暂不写入', 'Skip')}</option>
          </select>
          {item.options.find(option => option.target === placementFor(item))?.facts.slice(0, 3).join('、')}
        </label>)}
        <button type="button" className="workspace-primary" disabled={busy || unsaved || !editable || !Object.keys(selected).length}
          onClick={() => void applyKeywords()}>{t('应用关键词并返回预览', 'Apply keywords and review draft')}</button>
      </section>}
      {term && <p>{score.matched_keywords.find(item => item.keyword === term)?.locations.join('、') ||
        (score.injectable_keywords.includes(term) ? t('档案中有相关证据，可核对后补充。', 'Check the profile evidence before adding this term.') : t('简历正文尚未匹配。', 'This term has no match in the résumé.'))}</p>}
      {!onConfirmExport && score.recommendations.length > 0 && <details><summary>{t('编辑建议', 'Editing suggestions')}</summary><ul>{score.recommendations.map(tip => <li key={tip}>{tip}</li>)}</ul></details>}
    </>}
    <details className="score-reference" open={!!term}>
      <summary>{t('JD 原文', 'Job description')}</summary>
      <pre className="workbench-jd">{splitTerm(description, term).map((part, index) => index % 2 ? <mark key={index}>{part}</mark> : part)}</pre>
    </details>
    {onConfirmExport && <footer className="export-review-footer">
      <p role="status">{scoreRevision === revision && (remaining
        ? t(`${remaining} 个关键词尚未选择，可直接导出。`, `${remaining} keywords unreviewed. You can still export.`)
        : t(unmatched.length ? '未命中的关键词均已确认。' : '当前没有待确认的关键词。', unmatched.length ? 'All missing keywords have been reviewed.' : 'No keywords need review.'))}</p>
      <button type="button" className="workspace-primary" disabled={exporting || busy || unsaved || !editable} onClick={onConfirmExport}>
        <ArrowDownToLine size={15} />{exporting ? t('正在提交…', 'Submitting…') : t('生成正式简历并导出', 'Export final résumé')}
      </button>
    </footer>}
  </article>;
}

export function VersionChanges({ packageId, revision, onRestore }: {
  packageId: string; revision: number; onRestore?: (from: string, to: string) => void;
}) {
  const t = useLanguage();
  const [diff, setDiff] = useState<Change[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    api<Change[]>('/delivery/packages/' + packageId + '/diff', { signal: controller.signal }).then(setDiff).catch(reason => {
      if (!controller.signal.aborted) setError((reason as Error).message);
    });
    return () => controller.abort();
  }, [packageId, revision]);
  return <div>
    <h3>{t('与上一版的变化', 'Changes from the previous version')}</h3>
    {error && <p role="alert">{error}</p>}
    {diff?.length === 0 && <p>{t('当前没有可比较的改动。', 'No changes to compare.')}</p>}
    {diff?.map((item, index) => <div className="version-change" key={index}>
      {item.removed.map((line, lineNo) => <del key={lineNo}>{line}</del>)}
      {item.added.map((line, lineNo) => <ins key={lineNo}>{line}</ins>)}
      {onRestore && item.removed.length === 1 && item.added.length === 1 &&
        <button className="workspace-secondary" onClick={() => onRestore(item.added[0], item.removed[0])}>{t('保留原句', 'Keep original text')}</button>}
    </div>)}
  </div>;
}

export function PdfCheck({ packageId, pending }: { packageId: string; pending: boolean }) {
  const t = useLanguage();
  const [report, setReport] = useState<Check | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function check() {
    setBusy(true); setError('');
    try { setReport(await api<Check>('/delivery/packages/' + packageId + '/pdf-check')); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }
  return <article className="workspace-card workbench-side-card pdf-check">
    <h2>{t('PDF 可读性', 'PDF readability')}</h2>
    {!report && !pending && <p>{t('检查文字能否提取，并核对联系方式和章节顺序。', 'Check text extraction, contact information and reading order.')}</p>}
    <button className="workspace-secondary" onClick={() => void check()} disabled={pending || busy}>{busy ? <LoaderCircle className="spin" size={16}/> : <FileCheck2 size={16}/>}{t('检查已导出的 PDF', 'Check exported PDF')}</button>
    {pending && <p>{t('确认并导出当前简历后再检查。', 'Confirm and export the current résumé first.')}</p>}
    {error && <p role="alert">{error}</p>}
    {!pending && report && <>
      <dl>
        <div><dt>{t('页数', 'Pages')}</dt><dd>{report.pages}</dd></div>
        <div><dt>{t('提取字符数', 'Extracted characters')}</dt><dd>{report.characters.toLocaleString()}</dd></div>
        <div><dt>{t('联系方式', 'Contact details')}</dt><dd>{[report.has_email && t('邮箱', 'Email'), report.has_phone && t('电话', 'Phone')].filter(Boolean).join(' · ') || '—'}</dd></div>
        <div><dt>{t('章节读取顺序', 'Reading order')}</dt><dd>{report.section_order ? t('一致', 'Matched') : t('请复核', 'Needs review')}</dd></div>
      </dl>
      <ul>{report.headings.map(item => <li key={item.label}>{item.found ? <Check size={15} aria-label={t('已识别', 'Found')}/> : '—'} {item.label}</li>)}</ul>
      <details><summary>{t('查看提取正文', 'View extracted text')}</summary><pre className="workbench-jd">{report.text}</pre></details>
    </>}
  </article>;
}
