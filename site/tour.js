import { ask } from './agent.js';
import { variants } from './images.js';
import { existsSync } from 'node:fs';
import { icon, url } from './layout.js';

const views = [
  ['queue', 'Queue', 'Watch the live queue for progress, resource use and the reason each waiting job is in line.'],
  ['job', 'Job', 'Follow the live log alongside a waterfall of stages. Compare each stage with its usual time.'],
  ['order', 'Order', 'Choose an order mode and see how many waiting jobs qualify for the quick lane.'],
  ['statistics', 'Statistics', 'Find where the minutes went by project, node and source, including GitHub Actions.'],
  ['statistics-images', 'Docker images', 'See how much came from Docker Hub and each mirror, how fast, and what each could not serve.'],
  ['usage', 'Usage', 'Compare peak cores and memory with typical usage before you set a job’s size.'],
  ['storage', 'Storage', 'See what each branch keeps on disk and when automatic cleanup will reclaim it.'],
  ['notices', 'Notices', 'Find what’s blocking work, review requests for space and resume paused projects.'],
  ['starts', 'Start times', 'See when each waiting job should start and what would start it sooner.'],
  ['light-jobs', 'Light jobs', 'See which jobs run beside the full slots because they hardly use the node.'],
  ['waiting-downloads', 'Downloads', 'See how far each waiting job’s download is, before it takes a slot.'],
  ['remote', 'Remote access', 'Turn remote access on or off, follow what moves through your relay and revoke a lost dev machine.'],
  ['away-remote', 'From away', 'On a dev machine away from home, see and change what it may do there.'],
  ['question', 'Permission', 'Answer the one question that a job from away waits for.'],
  ['relay-switch', 'Relay switch', 'Start the relay from your dev machine, even when the node can’t be reached.'],
  ['password', 'Password', 'Set one shared password for the dashboard, change it or sign everyone else out.'],
  ['phone', 'Phone', 'Enable LAN access to check node resources from your phone on the same network.'],
];

// Some dashboard views have only one capture. Keep those in their original palette.
function image(id) {
  const light = `images/${id}-light.png`;
  const src = existsSync('../docs/' + light) ? light : `images/${id}-dark.png`;
  const files = variants(src);
  const pair = files ? ` data-light="${files.light}" data-dark="${files.dark}"` : '';
  return { src, attrs: `src="${src}"${pair}` };
}

export const tour = `<section id="dashboard" class="wrap">
  <div>
    <h2>Inside the dashboard</h2>
    ${ask('Open the dashboard for me.')}
    <p>Watch jobs live, change the queue order or resume a paused project yourself.</p>
  </div>
  <a href="${url('dashboard')}">Read the dashboard guide</a>
  <div class="tour">
    <div class="previews" role="group" aria-label="Dashboard views">
      <button aria-label="Previous view">${icon('chevron-left')}</button>
      <div class="views">
        ${views.map(([id, name], i) => `<button id="preview-${id}" aria-controls="view-${id}"
          aria-pressed="${i === 0}" tabindex="${i ? -1 : 0}"><img ${image(id).attrs} loading="lazy" alt="">${name}</button>`).join('')}
      </div>
      <button aria-label="Next view">${icon('chevron-right')}</button>
    </div>
    ${views.map(([id, name, caption], i) => {
      const { src, attrs } = image(id);
      return `<figure id="view-${id}" aria-labelledby="preview-${id}" ${i ? 'hidden' : ''}>
        <figcaption>${caption}</figcaption>
        <a href="${src}" aria-haspopup="dialog" aria-label="Enlarge ${name} screenshot">
          <img loading="lazy" ${attrs} alt="${name} dashboard view">
          <span>${icon('expand')} Enlarge</span>
        </a>
      </figure>`;
    }).join('')}
  </div>
  <dialog class="viewer" aria-label="Dashboard screenshots" aria-describedby="caption">
    <div class="tools">
      <button aria-label="Previous screenshot">${icon('chevron-left')}</button>
      <strong></strong>
      <button aria-label="Next screenshot">${icon('chevron-right')}</button>
      <button aria-label="Actual size" aria-pressed="false">${icon('zoom-in')}</button>
      <button aria-label="Close gallery" autofocus>${icon('x')}</button>
    </div>
    <div class="canvas"><img alt=""></div>
    <p id="caption" aria-live="polite"></p>
  </dialog>
</section>`;
