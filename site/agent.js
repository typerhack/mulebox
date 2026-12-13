import { readFileSync } from 'node:fs';
import { marked } from 'marked';
import { icon, url } from './layout.js';

const setup = readFileSync('../docs/setup.md', 'utf8');
const section = setup.split('## Let your coding agent install it')[1].split('\n## ')[0];
const prompt = marked.lexer(section).find(token => token.type === 'code').text;

export const ask = words => `<p class="ask">${icon('message-square')}“${words}”</p>`;

export const install = `<div class="instructions">
  <p>Paste this into Claude Code, Codex or another coding agent.
  Replace both <code>&lt;node&gt;</code> entries with your node’s SSH name.</p>
  <div class="prompt">
    <div><a href="${url('setup')}#let-your-coding-agent-install-it">Installation prompt</a>
      <button class="primary" id="copy-prompt">${icon('copy')}<span aria-live="polite">Copy prompt</span></button>
    </div>
    <p id="prompt">${prompt.replaceAll('&', '&amp;').replaceAll('<', '&lt;')}</p>
  </div>
</div>`;

export const exchange = `<div class="exchange">
    <h3>A fix with your agent</h3>
    <div class="switch" role="group" aria-label="Example agent">
      ${['Claude Code', 'Codex', 'Cursor'].map((name, i) =>
        `<button aria-pressed="${i === 0}">${name}</button>`).join('')}
    </div>
    <div>${icon('bot')}<strong>Claude Code</strong>
      <p><span id="intro" aria-live="polite">I installed the mulebox skill.</span> I checked the project rules with
      <code>mulebox contract</code> and the first <code>mulebox check</code> passed on build-1.</p>
    </div>
    <p class="you"><strong>You</strong> Fix the rounding bug in the price formatter.</p>
    <div>${icon('bot')}<strong>Claude Code</strong>
      <p>I fixed the formatter. <code>mulebox check related</code> passed.
      I started the full check with <code>mulebox check --detach</code>.
      The full check is queued. A boost would move it ahead of other jobs. Should I boost it?</p>
    </div>
    <p class="you"><strong>You</strong> Keep our place in line.</p>
    <div>${icon('bot')}<strong>Claude Code</strong>
      <p>I left it in line and used <code>mulebox wait</code> to get the result.
      The tests ran and the full check exited with code 0.</p>
    </div>
</div>`;
