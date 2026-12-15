import { ask } from './agent.js';
import { courier } from './illustrations.js';
import { url } from './layout.js';

export const runners = `<section class="wrap pair runners" id="runners">
  <div>
    <h2>GitHub Actions on your own hardware</h2>
    <p>Run CI on your node and save GitHub-hosted minutes. Each run joins the same fair
    queue as your agents’ jobs and starts when the node has room.</p>
    <p>A run can wait in GitHub’s own queue, where its time limit does not count, and get a
    runner only once there is room.
    <a href="${url('github-runners')}">How GitHub runners work</a>.</p>
    <p>For trusted private projects, point the runner at the project’s warm caches.
    With <a href="#testing">smart CI</a>, skip the heavy job when the same files and
    recipe already passed the full check.</p>
    ${courier}
    <p>The mule is happy to carry your box.</p>
  </div>
  <div>
    <h3>Connect a private repository</h3>
    ${ask('Register a runner for this repo.')}
    <p>Sign in to <code>gh</code> as a repository admin on your dev machine. Your agent can then register the runner.</p>
    <pre class="block"><code>mulebox runner register --repo example-org/example-app</code></pre>
    <p>Your agent directs trusted jobs to the runner with this workflow setting.</p>
    <pre class="block"><code>runs-on: [self-hosted, mulebox]</code></pre>
    <p>Keep pull requests from forks on GitHub-hosted runners.
    <a href="${url('agents')}#3-moving-github-actions-to-mulebox-runners">See the workflow for forks</a>.</p>
    <p>Public repositories require <a href="${url('install')}#github-runners">isolated runners</a>.
    Register with <code>--isolated</code> for a fresh one-job runner in its own container.</p>
  </div>
</section>`;
