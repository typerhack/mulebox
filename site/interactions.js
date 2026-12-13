const copy = document.querySelector('#copy-prompt');
const promptText = document.querySelector('#prompt');
let resetCopy;
copy.onclick = async () => {
  const label = copy.querySelector('span');
  try {
    await navigator.clipboard.writeText(promptText.textContent);
    label.textContent = 'Copied';
  } catch {
    window.getSelection().selectAllChildren(promptText);
    label.textContent = 'Copy manually';
  }
  clearTimeout(resetCopy);
  resetCopy = setTimeout(() => { label.textContent = 'Copy prompt'; }, 2000);
};

const agents = document.querySelectorAll('.switch button');
const intro = document.querySelector('#intro');
const skill = intro.textContent;
agents.forEach((agent, i) => {
  agent.onclick = () => {
    agents.forEach(button => button.setAttribute('aria-pressed', button === agent));
    for (const label of document.querySelectorAll('.exchange > div > strong')) {
      label.textContent = agent.textContent;
    }
    intro.textContent = i ? 'I read the mulebox agent guide.' : skill;
  };
});

const [back, forward] = document.querySelectorAll('.previews > button');
const previews = [...document.querySelectorAll('.views button')];
const panels = previews.map(preview => document.getElementById(preview.getAttribute('aria-controls')));
const viewer = document.querySelector('.viewer');
const canvas = viewer.querySelector('.canvas');
const photo = canvas.querySelector('img');
const [previous, next, zoom, closeGallery] = viewer.querySelectorAll('button');
let current = 0;
let slide;
let opener;

function select(index) {
  current = (index + previews.length) % previews.length;
  previews.forEach((preview, i) => {
    preview.setAttribute('aria-pressed', i === current);
    preview.tabIndex = i === current ? 0 : -1;
    panels[i].hidden = i !== current;
  });
  previews[current].scrollIntoView({ block: 'nearest', inline: 'center' });
}

function magnify(active) {
  canvas.classList.toggle('large', active);
  zoom.setAttribute('aria-pressed', active);
  canvas.tabIndex = active ? 0 : -1;
  canvas.scrollTo(0, 0);
}

function show(index) {
  slide = (index + previews.length) % previews.length;
  const panel = panels[slide];
  const name = previews[slide].textContent;
  magnify(false);
  photo.src = panel.querySelector('img').src;
  photo.alt = name + ' dashboard view';
  viewer.querySelector('strong').textContent = name + ' · ' + (slide + 1) + '/' + previews.length;
  viewer.querySelector('#caption').textContent = panel.querySelector('figcaption').textContent;
}

document.addEventListener('themechange', () => {
  if (viewer.open) photo.src = panels[slide].querySelector('img').src;
});

previews.forEach((preview, i) => {
  preview.onclick = () => select(i);
  preview.onkeydown = event => {
    const targets = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: previews.length - 1 };
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    select(targets[event.key]);
    previews[current].focus();
  };
  const link = panels[i].querySelector('a');
  link.onclick = event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    opener = link;
    viewer.showModal();
    show(i);
  };
});

back.onclick = () => select(current - 1);
forward.onclick = () => select(current + 1);
previous.onclick = () => show(slide - 1);
next.onclick = () => show(slide + 1);
closeGallery.onclick = () => viewer.close();
viewer.onclose = () => opener.focus({ preventScroll: true });
zoom.onclick = photo.onclick = () => magnify(!canvas.classList.contains('large'));

// Native modal dialogs handle Escape and make the page inert. Cycle past browser chrome.
viewer.onkeydown = event => {
  if (event.target === canvas && canvas.tabIndex === 0 && event.key.startsWith('Arrow')) return;
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    show(slide + (event.key === 'ArrowLeft' ? -1 : 1));
  }
  if (event.key !== 'Tab') return;
  const controls = [...viewer.querySelectorAll('button, [tabindex="0"]')];
  const edge = event.shiftKey ? controls[0] : controls.at(-1);
  if (document.activeElement === edge) {
    event.preventDefault();
    (event.shiftKey ? controls.at(-1) : controls[0]).focus();
  }
};

// Leave pinch zoom and panning a full-resolution image to the browser.
let start;
canvas.ontouchstart = event => {
  start = event.touches.length === 1 && !canvas.classList.contains('large') && event.touches[0];
};
canvas.ontouchcancel = () => { start = null; };
canvas.ontouchend = event => {
  if (!start) return;
  const end = event.changedTouches[0];
  const dx = end.clientX - start.clientX;
  const dy = end.clientY - start.clientY;
  start = null;
  if (Math.abs(dx) > Math.max(40, Math.abs(dy) * 1.5)) show(slide + (dx < 0 ? 1 : -1));
};
