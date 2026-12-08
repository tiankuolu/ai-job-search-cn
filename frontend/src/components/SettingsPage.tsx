import { useEffect, useState } from 'react';
import { ArrowLeft, Cable, Cpu, Globe, LoaderCircle, Plus, RefreshCw } from 'lucide-react';
import { api } from '../types';
import { useLanguage, type Language } from '../language';
import '../styles/settings.css';

type Provider = { id: string; label: string; base_url: string };
type CustomApi = { id: string; name: string; base_url: string; model: string; reasoning_effort: string; has_api_key: boolean };
export type ModelSettings = {
  provider: string;
  model: string;
  base_url: string;
  reasoning_effort: string;
  thinking_mode: string;
  context_window: number;
  ui_language: Language;
  content_language: Language;
  has_api_key: boolean;
  providers: Provider[];
  custom_api_id: string | null;
  custom_apis: CustomApi[];
};
type ModelOption = { id: string; label: string };
type ChatGpt = { connected: boolean; email?: string; plan_declined?: boolean };

function request(method: string, body?: object): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' },
    ...(body ? { body: JSON.stringify(body) } : {}) };
}

export default function SettingsPage({ onSaved, onBack }: { onSaved: (language: Language) => void; onBack: () => void }) {
  const t = useLanguage();
  const [form, setForm] = useState<ModelSettings | null>(null);
  const [section, setSection] = useState<'model' | 'language'>('model');
  const [key, setKey] = useState('');
  const [clearKey, setClearKey] = useState(false);
  const [customName, setCustomName] = useState('');
  const [addingCustom, setAddingCustom] = useState(false);
  const [options, setOptions] = useState<ModelOption[]>([]);
  const [account, setAccount] = useState<ChatGpt | null>(null);
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const outcome = new URLSearchParams(window.location.search).get('chatgpt');
    async function load() {
      const [settings, status] = await Promise.all([
        api<ModelSettings>('/model-settings'), api<ChatGpt>('/model-settings/chatgpt'),
      ]);
      setAccount(status);
      setCustomName(outcome ? '' : settings.custom_apis.find(item => item.id === settings.custom_api_id)?.name || '');
      setForm(outcome ? { ...settings, provider: 'chatgpt', custom_api_id: null, base_url: 'https://api.openai.com/v1',
        model: settings.provider === 'chatgpt' ? settings.model : '' } : settings);
      if (outcome === 'connected') {
        setMessage(t('已连接 ChatGPT。请选择模型并保存。', 'ChatGPT connected. Choose a model and save.'));
      } else if (outcome) {
        setError(t('ChatGPT 授权未完成。', 'ChatGPT authorization was not completed.'));
      }
      if (outcome) window.history.replaceState(null, '', window.location.pathname + '#settings');
    }
    void load().catch(reason => setError((reason as Error).message));
  }, []);

  function update(change: Partial<ModelSettings>) {
    setForm(current => current ? { ...current, ...change } : current);
    setMessage(''); setError('');
  }

  function changeProvider(id: string) {
    if (!form) return;
    const provider = form.providers.find(item => item.id === id);
    const custom = form.custom_apis.find(item => item.id === id);
    setKey(''); setClearKey(false); setOptions([]);
    setAddingCustom(false); setCustomName(custom?.name || '');
    update({ provider: custom ? 'compatible' : id, custom_api_id: custom?.id || null,
      model: custom?.model || '', base_url: custom?.base_url || provider?.base_url || '',
      reasoning_effort: custom?.reasoning_effort || 'auto', thinking_mode: 'auto', has_api_key: custom?.has_api_key || false });
  }

  function addCustomApi() {
    changeProvider('compatible');
    setAddingCustom(true);
  }

  function changeBaseUrl(baseUrl: string) {
    const saved = form?.custom_apis.find(item => item.id === form.custom_api_id && item.base_url === baseUrl.trim().replace(/\/+$/, ''));
    setClearKey(false);
    update({ base_url: baseUrl, has_api_key: saved?.has_api_key || false });
  }

  function payload() {
    if (!form) throw new Error('Settings unavailable');
    const { has_api_key: _hasKey, providers: _providers, custom_apis: _customApis, ...values } = form;
    return { ...values, ...(addingCustom || form.custom_api_id ? { custom_api_name: customName.trim() } : {}),
      ...(key.trim() ? { api_key: key.trim() } : clearKey ? { api_key: '' } : {}) };
  }

  async function perform(action: string) {
    setBusy(action); setError(''); setMessage('');
    try {
      if (action === 'models') {
        const result = await api<{ models: ModelOption[] }>('/model-settings/models', request('POST', payload()));
        setOptions(result.models);
        if (result.models.length === 1 && !form?.model) update({ model: result.models[0].id });
        setMessage(result.models.length ? t('模型列表已更新。', 'Model list refreshed.')
          : t('服务未返回可选模型，可以手动填写模型名。', 'No models were returned. You can enter a model name.'));
      } else if (action === 'test') {
        const result = await api<{ model: string; reply: string }>('/model-settings/test', request('POST', payload()));
        setMessage(t('连接成功。', 'Connected.') + ' ' + result.model + (result.reply ? ' · ' + result.reply : ''));
      } else if (action === 'login') {
        const result = await api<{ authorization_url: string }>('/model-settings/chatgpt/login', request('POST'));
        window.location.assign(result.authorization_url);
      } else if (action === 'logout') {
        await api('/model-settings/chatgpt/logout', request('POST'));
        setAccount(await api<ChatGpt>('/model-settings/chatgpt'));
        setOptions([]);
      } else {
        const saved = await api<ModelSettings>('/model-settings', request('PUT', payload()));
        setForm(saved); setKey(''); setClearKey(false); setAddingCustom(false);
        setCustomName(saved.custom_apis.find(item => item.id === saved.custom_api_id)?.name || '');
        onSaved(saved.ui_language);
        setMessage(saved.ui_language === 'en' ? 'Settings saved.' : '设置已保存。');
      }
    } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(''); }
  }

  const provider = form?.provider;
  const usesKey = provider && !['environment', 'chatgpt', 'ollama'].includes(provider);
  const namedCustom = provider === 'compatible' && (addingCustom || !!form?.custom_api_id);
  return <main className="model-settings-page">
    <header className="settings-header">
      <button className="workspace-secondary" onClick={onBack}><ArrowLeft size={17} />{t('返回工作台', 'Back to workbench')}</button>
      <h1>{t('设置', 'Settings')}</h1>
    </header>
    <div className="settings-layout">
      <nav aria-label={t('设置分组', 'Settings sections')}>
        <button aria-current={section === 'model' ? 'page' : undefined} onClick={() => setSection('model')}><Cpu size={17} />{t('模型与连接', 'Models and connection')}</button>
        <button aria-current={section === 'language' ? 'page' : undefined} onClick={() => setSection('language')}><Globe size={17} />{t('语言', 'Language')}</button>
      </nav>
      <section className="settings-content">
        {error && <p className="settings-feedback error" role="alert">{error}</p>}
        {message && <p className="settings-feedback" role="status">{message}</p>}
        {form ? <form onSubmit={event => { event.preventDefault(); void perform('save'); }}>
          {section === 'model' ? <>
            <div className="settings-panel">
              <h2>{t('模型供应商', 'Model provider')}</h2>
              <label>{t('供应商', 'Provider')}<select value={form.custom_api_id || form.provider} disabled={!!busy} onChange={event => changeProvider(event.target.value)}>
                <option value="environment">{t('启动环境配置', 'Startup configuration')}</option>
                {form.providers.map(item => <option key={item.id} value={item.id}>{item.id === 'chatgpt' ? t('ChatGPT 订阅', 'ChatGPT plan')
                  : item.id === 'compatible' ? t('手动配置兼容接口', 'Manual compatible endpoint') : item.label}</option>)}
                {!!form.custom_apis.length && <optgroup label={t('已保存的自定义 API', 'Saved custom APIs')}>
                  {form.custom_apis.map(item => <option key={item.id} value={item.id}>{item.name} · {item.model}</option>)}
                </optgroup>}
              </select></label>
              <button type="button" className="workspace-secondary" disabled={!!busy || addingCustom} onClick={addCustomApi}>
                <Plus size={15} />{t('添加自定义 API', 'Add custom API')}
              </button>
              {namedCustom && <label>{t('配置名称', 'Configuration name')}
                <input value={customName} maxLength={80} disabled={!!busy} onChange={event => setCustomName(event.target.value)} />
              </label>}
              {provider === 'environment' && <p className="settings-help">{t('继续使用启动时的环境变量与模型配置。', 'Uses the model and environment variables provided at startup.')}</p>}
              {provider !== 'environment' && provider !== 'chatgpt' && <label>{t('服务地址', 'Service URL')}
                <input type="url" value={form.base_url} disabled={!!busy} readOnly={!['ollama', 'compatible'].includes(form.provider)}
                  onChange={event => changeBaseUrl(event.target.value)} placeholder={provider === 'ollama' ? 'http://127.0.0.1:11434' : 'https://api.example.com/v1'} />
              </label>}
              {usesKey && <label>API Key<input type="password" autoComplete="off" value={key} placeholder={form.has_api_key ? t('已保存密钥', 'Key saved') : t('输入 API Key', 'Enter API key')} onChange={event => { setKey(event.target.value); setClearKey(false); }} /></label>}
              {usesKey && form.has_api_key && <label className="settings-inline"><input type="checkbox" checked={clearKey} onChange={event => { setClearKey(event.target.checked); setKey(''); }} />{t('清除已保存的密钥', 'Remove saved API key')}</label>}
              {provider === 'chatgpt' && <div className="settings-connection">
                <strong>{account?.connected ? t('ChatGPT 已连接', 'ChatGPT connected') : t('ChatGPT 未连接', 'ChatGPT disconnected')}</strong>
                {account?.email && <span>{account.email}</span>}
                <button type="button" disabled={!!busy} className="workspace-secondary" onClick={() => void perform(account?.connected ? 'logout' : 'login')}>{account?.connected ? t('断开连接', 'Disconnect') : t('使用 ChatGPT 登录', 'Sign in with ChatGPT')}</button>
                <p className="settings-help">{t('需要授权使用订阅额度。请求发送到 OpenAI。请在运行工作台的电脑上完成登录。', 'Authorize plan usage. Requests go to OpenAI. Sign in on the computer running the workbench.')}</p>
              </div>}
              <label>{t('模型', 'Model')}<input value={form.model} list="available-models" readOnly={provider === 'environment'} onChange={event => update({ model: event.target.value })} /></label>
              <datalist id="available-models">{options.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</datalist>
              {provider !== 'environment' && <button className="workspace-secondary" type="button" disabled={!!busy || provider === 'chatgpt' && !account?.connected} onClick={() => void perform('models')}><RefreshCw size={15} />{t('读取模型列表', 'Load models')}</button>}
            </div>
            <div className="settings-panel">
              <h2>{t('推理设置', 'Reasoning')}</h2>
              <label>{t('推理强度', 'Reasoning effort')}<select value={form.reasoning_effort} disabled={provider === 'environment' || provider === 'qwen' || provider === 'ollama' && !form.model.toLowerCase().includes('gpt-oss')} onChange={event => update({ reasoning_effort: event.target.value })}>
                <option value="auto">{t('模型默认', 'Model default')}</option><option value="low">{t('低', 'Low')}</option>
                <option value="medium">{t('中', 'Medium')}</option><option value="high">{t('高', 'High')}</option><option value="max">{t('最高', 'Maximum')}</option>
              </select></label>
              <label>{t('思考模式', 'Thinking mode')}<select value={form.thinking_mode} disabled={provider === 'environment' || !['ollama', 'anthropic', 'qwen', 'deepseek', 'chatgpt'].includes(provider || '')} onChange={event => update({ thinking_mode: event.target.value })}>
                <option value="auto">{t('模型默认', 'Model default')}</option><option value="enabled">{t('开启', 'On')}</option><option value="disabled">{t('关闭', 'Off')}</option>
              </select></label>
              {provider === 'ollama' && <label>{t('本地上下文长度', 'Local context length')}
                <select value={form.context_window} onChange={event => update({ context_window: Number(event.target.value) })}>
                  {[4096, 8192, 16384, 32768, 65536, 131072].map(size => <option key={size} value={size}>{size.toLocaleString()} tokens</option>)}
                </select></label>}
              <p className="settings-help">{t('可用选项取决于模型。测试连接会发送 hi 并显示模型回复。', 'Support varies by model. Test connection sends hi and shows the reply.')}</p>
            </div>
          </> : <div className="settings-panel">
            <h2>{t('语言', 'Language')}</h2>
            <label>{t('界面语言', 'Interface language')}<select value={form.ui_language} onChange={event => update({ ui_language: event.target.value as Language })}>
              <option value="zh">简体中文</option><option value="en">English</option>
            </select></label>
            <label>{t('简历输出', 'Résumé output')}<select value={form.content_language} onChange={event => update({ content_language: event.target.value as Language })}>
              <option value="zh">{t('中文简历', 'Chinese résumé')}</option><option value="en">{t('中文简历及英文副本', 'Chinese résumé and English copy')}</option>
            </select></label>
            <p className="settings-help">{t('开启英文副本后，新生成的申请材料同时包含英文简历。', 'When enabled, newly generated applications include an English résumé.')}</p>
          </div>}
          <div className="settings-actions">
            {!!busy && <LoaderCircle className="spin" size={18} aria-label={t('正在处理', 'Working')} />}
            {section === 'model' && <button className="workspace-secondary" type="button" disabled={!!busy || !form.model || provider === 'chatgpt' && !account?.connected} onClick={() => void perform('test')}><Cable size={16} />{t('测试连接', 'Test connection')}</button>}
            <button type="submit" className="workspace-primary" disabled={!!busy || namedCustom && !customName.trim() || provider !== 'environment' && (!form.model.trim() || provider === 'compatible' && !form.base_url.trim() || provider === 'chatgpt' && !account?.connected)}>
              {section === 'model' && namedCustom ? t('保存并使用', 'Save and use') : t('保存设置', 'Save settings')}
            </button>
          </div>
        </form> : !error && <p role="status">{t('正在读取设置…', 'Loading settings…')}</p>}
      </section>
    </div>
  </main>;
}
