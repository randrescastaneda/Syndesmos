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
for (const button of all('.copy')) {
  button.onclick = async () => {
    const code = button.closest('.snippet').querySelector('code');
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = 'Copied';
    } catch {
      window.getSelection().selectAllChildren(code);
      button.textContent = 'Selected';
    }
    setTimeout(()=>button.textContent='Copy',1900);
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
  const matches = records.filter(row=>words.every(w=>row.join(' ').toLowerCase().includes(w)));
  const score = row => {
    const query = words.join(' ');
    const title = row[1].toLowerCase();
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
