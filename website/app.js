const all = selector => [...document.querySelectorAll(selector)];
const one = selector => document.querySelector(selector);

one('.hamburger').onclick = e => {
  const open = one('nav').classList.toggle('open');
  e.currentTarget.setAttribute('aria-expanded', open);
};

for (const tab of all('[data-lang]')) {
  tab.onclick = () => {
    for (const other of all('[data-lang]')) other.setAttribute('aria-pressed', other === tab);
    for (const view of all('[data-view]')) view.hidden = view.dataset.view !== tab.dataset.lang;
  };
}
for (const node of all('[data-lines]')) {
  node.onclick = () => {
    const lab = node.closest('.lab');
    const lines = node.dataset.lines.split(' ');
    lab.querySelectorAll('[data-lines]').forEach(btn => btn.setAttribute('aria-pressed',btn===node));
    lab.querySelectorAll('[data-line]').forEach(row => row.classList.toggle('selected', lines.includes(row.dataset.line)));
    lab.querySelector('.visual p').textContent = node.dataset.info;
  };
}
// Only substitute executable names at the beginning of actual command lines.
const formats = {
  standard: 'syndesmos',
  unix: '"$HOME/.syndesmos/agent/venv/bin/syndesmos"',
  windows: '& "$HOME\\.syndesmos\\agent\\venv\\Scripts\\syndesmos.exe"'
};
const commands = all('.launcher select').map(select => {
  const code = select.closest('.snippet').querySelector('code');
  return {select, code, original:code.textContent};
});
function setFormat(mode) {
  if (!Object.hasOwn(formats,mode)) mode='standard';
  for (const {select,code,original} of commands) {
    select.value = mode;
    code.textContent = original.replace("| python3 ", mode==="windows"?"| py -3 ":"| python3 ").replace(/^syndesmos /gm, () => formats[mode]+' ');
  }
  try { sessionStorage.setItem('syndesmos-shell',mode); } catch {}
}
for (const {select} of commands) select.onchange = () => setFormat(select.value);
try { setFormat(sessionStorage.getItem('syndesmos-shell')); } catch {}

if (one('.start')) {
  let client='codex', route='prompt';
  const manual = one('[data-panel="manual"]');
  const [check,install] = manual.querySelectorAll('pre code');
  function configure() {
    for (const btn of all('[data-route]')) btn.setAttribute('aria-pressed',btn.dataset.route===route);
    for (const btn of all('[data-client]')) btn.setAttribute('aria-pressed',btn.dataset.client===client);
    manual.hidden = route === 'prompt';
    one('[data-panel="prompt"]').hidden = !manual.hidden;
    if (manual.hidden) return;
    const launcher = route==='unix' ? 'python3' : 'py -3';
    const base = launcher+' -I scripts/setup_agent.py ';
    check.textContent = base+'check';
    install.textContent = base+'install'+(client==='none'?'':' --client '+client)+' --sample';
    one('.choice').textContent = client==='none'
      ? 'Install the engine and survey sample without changing client settings.'
      : 'Install the engine and sample, then add the skill and read-only survey connection to '+(client==='codex'?'Codex':'Claude Code')+'.';
    setFormat(route);
  }
  for (const btn of all('[data-route]')) btn.onclick = () => { route=btn.dataset.route; configure(); };
  for (const btn of all('[data-client]')) btn.onclick = () => { client=btn.dataset.client; configure(); };
}
for (const button of all('.copy')) {
  const original = button.textContent;
  button.onclick = async () => {
    const code = button.closest('.snippet,.quick').querySelector('pre code');
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = 'Copied';
    } catch {
      if (button.closest('.quick')) {
        location.href='docs.html#agent-install';
        return;
      }
      window.getSelection().selectAllChildren(code);
      button.textContent = 'Selected';
    }
    setTimeout(()=>button.textContent=original,1900);
  };
}

const dialog = one('dialog');
const input = one('input');
const results = one('#results');
let records;
function render() {
  if (!records) return;
  const words = input.value.trim().toLowerCase().split(/\s+/);
  results.replaceChildren();
  const matches = records.filter(row=>words.every(w=>(row.join(' ')+(row[2]==='docs.html#agent-install'?' get started setup':'')).toLowerCase().includes(w)));
  const score = row => {
    const query = words.join(' ');
    const title = row[1].toLowerCase();
    if (['install','installation','setup','get started'].includes(query) && row[2]==='docs.html#agent-install') return 110;
    if (query && (title===query || title==='syndesmos '+query)) return 100;
    return words.reduce((s,w)=>s+Number(title.includes(w)),0);
  };
  for (const [category,title,url] of matches.sort((a,b)=>score(b)-score(a))) {
    const a = document.createElement('a');
    const label = document.createElement('small');
    label.textContent = category;
    a.href = url;
    a.append(label,title);
    a.onclick = ()=>dialog.close();
    results.append(a);
  }
  if (!matches.length) results.append(Object.assign(document.createElement('p'),{textContent:'No matches. Try callers, Stata, or Codex.'}));
  results.scrollTop = 0;
}
async function showSearch() {
  dialog.showModal();
  input.focus();
  input.select();
  try {
    records ??= await (await fetch(document.body.dataset.search)).json();
    render();
  } catch {
    results.textContent = 'Search could not load. Check your connection and try again.';
  }
}
one('.search').onclick = showSearch;
one('#close').onclick = ()=>dialog.close();
dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
input.oninput = render;
document.addEventListener('keydown', e => {
  if (!dialog.open && (e.key==='/' || ((e.metaKey||e.ctrlKey) && e.key==='k'))) {
    e.preventDefault();
    showSearch();
  } else if (dialog.open) {
    const links = all('#results a');
    const i = links.indexOf(document.activeElement);
    if (e.key==='Enter' && e.target===input) links[0]?.click();
    if (e.key==='ArrowDown' || e.key==='ArrowUp') {
      e.preventDefault();
      (links[i+(e.key==='ArrowDown'?1:-1)] || input).focus();
    }
  } else if (e.key==='Escape' && one('nav.open')) one('.hamburger').click();
});
const anchors = all('aside a');
if (anchors.length) {
  const track = () => {
    const current = anchors.filter(a=>one(a.hash).getBoundingClientRect().top<150).pop();
    for (const a of anchors) a.classList.toggle('active', a===current);
    if (current && window.innerWidth > 910) {
      const list = one('aside');
      const rect = current.getBoundingClientRect();
      if (rect.bottom>list.getBoundingClientRect().bottom || rect.top<list.getBoundingClientRect().top)
        list.scrollTop += rect.top-150;
    }
  };
  window.addEventListener('scroll',track,{passive:true});
  track();
}

const toc = one('.toc');
if (toc) {
  toc.onclick = () => toc.setAttribute('aria-expanded',toc.getAttribute('aria-expanded')!=='true');
  for (const a of anchors) a.onclick = () => toc.setAttribute('aria-expanded','false');
}
