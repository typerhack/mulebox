import { repo, url } from './layout.js';

const questions = [
  ['Do I need GitHub?', 'No. You can check a local Git project over SSH without pushing it anywhere.'],
  ['Does it work without agents?', 'Yes. Run <code>mulebox check</code> yourself from your project directory.'],
  ['Is Docker required?', 'No. Jobs can run directly on the node. Compose jobs and isolated runners need Docker.'],
  ['Where do my secrets go?', `mulebox excludes recognized files such as <code>.env</code> and SSH keys from uploads.
    Log redaction can miss values. Keep secrets out of source files, job commands and <code>.mulebox.yml</code>.`],
  ['Is it free?', `Yes. mulebox is <a href="${repo}/blob/main/LICENSE">MIT licensed</a> and runs on your own hardware.
    You don’t need a mulebox account or a cloud service.`],
  ['What if the node is offline?', `Queued jobs wait for an eligible node. If you can’t reach the coordinator,
    reconnect and run <code>mulebox wait &lt;job-id&gt;</code> if you got a job ID. Otherwise, retry your check.`],
];

export const questionsAndProject = `<section class="wrap rows" id="faq">
  <h2>Frequently asked questions</h2>
  ${questions.map(([question, answer]) => `<div><h3>${question}</h3><p>${answer}</p></div>`).join('')}
  <div id="windows"><h3>Which systems can I use?</h3>
    <p>Use Linux or macOS on your dev machine and a Linux PC with systemd or a Mac as your node.
    Windows isn’t supported. Our mule is still figuring out how to press three keys with two hooves.</p>
  </div>
</section>
<section class="band"><div class="wrap pair">
  <div>
    <h2>Found a problem?</h2>
    <p>Tell your agent “report this to mulebox”. It runs <code>mulebox feedback draft</code>
    to prepare a scrubbed issue locally. Nothing is sent. Review it for private details.
    Once you approve, the agent runs <code>mulebox feedback post</code> to open the GitHub issue.</p>
    <p>Run <code>mulebox feedback guide</code> for instructions or
    <a href="${repo}/issues">browse GitHub issues</a>.</p>
  </div>
  <div>
    <h2>Built in the open</h2>
    <p>Since November 2026, mulebox has shipped over 60 releases, including 54 with
    <a href="${url('releasing')}#signed-tags">signed tags</a>. Ahead of 2.0, we’re moving
    mulebox to Rust piece by piece.</p>
    <p>Read the <a href="${repo}/blob/main/PROJECT_LOG.md">changelog</a> or
    follow the <a href="${repo}/blob/main/docs/phases.md">roadmap</a>.</p>
  </div>
</div></section>`;
