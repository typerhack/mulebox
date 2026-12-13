const find = selector => document.querySelector(selector);
const menu = find('#menu');
const guides = find('#guides');
const dialog = find('dialog');
const input = find('input');
const results = find('#results');
let sections;

function toggleMenu(open) {
  guides.classList.toggle('open', open);
  menu.setAttribute('aria-expanded', String(open));
}
menu.onclick = () => toggleMenu(!guides.classList.contains('open'));
guides.onclick = () => toggleMenu(false);
const selected = find('#guides [aria-current]');
if (selected.offsetTop > guides.clientHeight) guides.scrollTop = selected.offsetTop - guides.clientHeight / 2;

function showResults() {
  if (!sections) return;
  const query = input.value.trim().toLowerCase();
  const hits = [];
  for (const item of sections) {
    const title = item.page + ' / ' + item.heading;
    const command = item.href.startsWith('commands.html') && query.startsWith('mulebox ');
    const score = title.toLowerCase().includes(query) ? 3 : 1;
    const match = item.text.toLowerCase().indexOf(query);
    if (score === 1 && match < 0) continue;
    hits.push({ ...item, title, score: command ? score + 1 : score, match });
  }
  results.replaceChildren();
  const seen = new Set();
  for (const hit of hits.sort((a, b) => b.score - a.score)) {
    if (!query && seen.has(hit.page)) continue;
    seen.add(hit.page);
    const link = document.createElement('a');
    link.href = hit.href;
    link.textContent = query ? hit.title : hit.page;
    const snippet = document.createElement('span');
    const start = Math.max(0, hit.match - 45);
    snippet.textContent = (start ? '…' : '') + hit.text.slice(start, start + 155);
    link.append(snippet);
    link.onclick = () => dialog.close();
    results.append(link);
    if (results.childElementCount === 20) break;
  }
  if (!results.childElementCount) results.textContent = 'No matches. Try a command or error code.';
  results.scrollTop = 0;
}

find('#search').onclick = async () => {
  toggleMenu(false);
  dialog.showModal();
  input.select();
  try {
    sections ??= await (await fetch('search.json')).json();
    showResults();
  } catch {
    results.textContent = 'Search could not load. Use the navigation to browse the guides.';
  }
};
input.oninput = showResults;
input.onkeydown = event => {
  if (event.isComposing) return;
  if (event.key === 'Escape') {
    // A search input can consume Escape to clear its value before the dialog sees it.
    event.preventDefault();
    dialog.close();
  } else if (event.key === 'Enter') {
    event.preventDefault();
    results.querySelector('a')?.click();
  }
};
document.addEventListener('keydown', event => {
  if (dialog.open) return;
  if (event.key === 'Escape') toggleMenu(false);
  if (event.key === '/' && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault();
    find('#search').click();
  }
});

for (const pre of document.querySelectorAll('pre')) {
  const block = document.createElement('div');
  block.className = 'block';
  pre.replaceWith(block);
  block.append(pre);
  if (!navigator.clipboard) continue;
  const button = document.createElement('button');
  button.setAttribute('aria-label', 'Copy code');
  button.innerHTML = find('#copy').innerHTML;
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(pre.textContent.trimEnd());
      button.innerHTML = find('#copied').innerHTML;
      button.setAttribute('aria-label', 'Copied');
    } catch {
      window.getSelection().selectAllChildren(pre);
      button.textContent = 'Copy manually';
    }
    setTimeout(() => {
      button.innerHTML = find('#copy').innerHTML;
      button.setAttribute('aria-label', 'Copy code');
    }, 1800);
  };
  block.append(button);
}

const links = [...document.querySelectorAll('.toc a')];
function markSection() {
  const current = links.findLast(link =>
    document.getElementById(link.hash.slice(1)).getBoundingClientRect().top <= 110);
  for (const link of links) {
    if (link === current) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
document.addEventListener('scroll', markSection, { passive: true });
markSection();
