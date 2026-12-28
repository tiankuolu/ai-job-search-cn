(() => {
  const sheet = document.querySelector('main.sheet');
  let readOnly = resumeEditorConfig.readOnly;
  const send = (type, data = {}) => parent.postMessage({type, packageId: resumeEditorConfig.packageId, ...data}, '*');
  // Keep the frame in viewport coordinates so pointer hits and the caret agree.
  const reportHeight = () => send('resume.height', {height: Math.ceil(sheet.getBoundingClientRect().height)});
  function fitSheet() {
    sheet.style.zoom = String(Math.min(1, window.innerWidth / 794));
    reportHeight();
  }
  window.addEventListener('resize', fitSheet);
  fitSheet();
  const setMode = value => {
    readOnly = value;
    sheet.contentEditable = String(!readOnly);
  };
  setMode(readOnly);
  sheet.setAttribute('aria-label', '简历正文');
  sheet.setAttribute('role', 'textbox');
  sheet.setAttribute('aria-multiline', 'true');
  // 沙箱内的键盘事件不会冒泡到工作台。只转交这两个界面快捷键。
  window.addEventListener('keydown', event => {
    if (event.isComposing || event.defaultPrevented) return;
    if (event.key === 'Escape') send('resume.escape');
    if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      send('resume.find-job');
    }
  });
  sheet.addEventListener('input', () => {
    if (!readOnly) send('resume.changed', {content: sheet.innerHTML});
    reportHeight();
  });
  sheet.addEventListener('paste', event => {
    if (readOnly) return;
    event.preventDefault();
    document.execCommand('insertText', false, event.clipboardData.getData('text/plain'));
  });
  sheet.addEventListener('click', event => {
    if (event.target.closest('a')) event.preventDefault();
  });
  const style = document.createElement('style');
  style.textContent = '::highlight(ats-term) { background: #ffdf75; color: #132014; }';
  document.head.append(style);
  function highlight(word) {
    if (!window.Highlight || !CSS.highlights) return;
    CSS.highlights.delete('ats-term');
    if (typeof word !== 'string' || !word.trim()) return;
    const matches = new Highlight();
    const walker = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
    const term = word.toLowerCase();
    let first;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent.toLowerCase();
      for (let at = text.indexOf(term); at >= 0; at = text.indexOf(term, at + term.length)) {
        if (at + term.length > node.length) break;
        const range = new Range();
        range.setStart(node, at);
        range.setEnd(node, at + term.length);
        matches.add(range);
        first ||= node.parentElement;
      }
    }
    CSS.highlights.set('ats-term', matches);
    first?.scrollIntoView({ block: 'nearest' });
  }
  window.addEventListener('message', event => {
    if (event.source !== parent || event.data?.packageId !== resumeEditorConfig.packageId) return;
    if (event.data.type === 'resume.mode') setMode(event.data.readOnly);
    if (event.data.type === 'resume.fields' && !readOnly && typeof event.data.content === 'string') {
      sheet.innerHTML = event.data.content;
      reportHeight();
    }
    if (event.data.type === 'resume.highlight') highlight(event.data.word);
    if (event.data.type === 'resume.restore' && !readOnly) {
      const {from, to} = event.data;
      if (typeof from !== 'string' || typeof to !== 'string' || !from || !to) return;
      const candidates = [...sheet.querySelectorAll('li,h1,h2,div > strong')].filter(
        item => item.textContent.trim().replace(/\s+/g, ' ') === from);
      if (candidates.length !== 1) {
        send('resume.restore-unavailable');
        return;
      }
      candidates[0].textContent = to;
      sheet.dispatchEvent(new Event('input'));
    }
    if (event.data.type === 'resume.snapshot') send('resume.snapshot', {requestId: event.data.requestId, content: sheet.innerHTML});
    if (event.data.type === 'resume.format' && !readOnly) {
      if (['bold', 'italic', 'underline', 'undo', 'redo'].includes(event.data.command)) document.execCommand(event.data.command);
    }
  });
  new ResizeObserver(reportHeight).observe(sheet);
  document.fonts.ready.then(reportHeight);
  send('resume.ready', {revision: resumeEditorConfig.revision, content: sheet.innerHTML});
})();
