import { ask } from './agent.js';
import { icon, url } from './layout.js';

const cases = [
  ['Same files', 'Skip', 'The checkout matches the files and committed recipe that passed the full check within 24 hours, with no later failure.'],
  ['Merge changed files', 'Run', 'The merge brought in new code. The earlier pass only covers the files the agent tested.'],
  ['Related tests only', 'Run', 'The agent tested the formatter, but the node has no full pass for this checkout.'],
  ['Standard CI', 'Run', 'With mulebox gate off, every CI job runs and related checks use the full job.'],
];

export const gate = `<section id="testing" class="band"><div class="wrap">
  <h2>Test less, wait less</h2>
  <div class="pair">
    <div class="path">
      <div>
        ${icon('file-pen-line')}
        <h3>While editing</h3>
        ${ask('Run only the tests this change touches.')}
        <code>mulebox check related</code>
        <p>Change a price formatter and your configured test runner can run just the tests
        that import it. Change a lockfile or delete a file and mulebox runs the full job.</p>
        <a href="${url('features')}#related-tests">Set up related tests</a>
      </div>
      <div>
        ${icon('list-checks')}
        <h3>Before you say it passed</h3>
        ${ask('Run the full check before we merge.')}
        <code>mulebox check</code>
        <p>Run the project’s full check, called the gate. A related result never counts
        as a full pass. If several branches are ready, your agent can merge the ones you
        approve into a train and run one gate on the combined code.</p>
      </div>
      <div>
        ${icon('git-pull-request')}
        <h3>After you push</h3>
        ${ask('See if this checkout already passed.')}
        <code>mulebox passed check</code>
        <p>Your agent adds this step to GitHub Actions on a mulebox runner. It asks the node
        whether the checkout already passed. If the node can’t confirm it, CI runs the check.</p>
        <a href="${url('agents')}#1g-ci-asks-the-node">See the GitHub Actions workflow</a>
      </div>
    </div>
    <div class="decision">
      <h3>What will smart CI run?</h3>
      <p>Suppose your full check covers Linux tests. GitHub Actions also tests macOS. Select a scenario to see why each job runs or skips.</p>
      <div class="cases">
        <div><span>Scenario</span><span>Linux</span><span>macOS</span></div>
        ${cases.map(([name, result, why], index) => `<details name="scenario" ${index === 0 ? 'open' : ''}>
          <summary aria-label="${name}. Linux tests: ${result}. macOS tests: Run.">
            <strong>${icon('chevron-right')}${name}</strong>
            <span>${result}</span>
            <span>Run</span>
          </summary>
          <p>${why} The macOS job runs independently.</p>
        </details>`).join('')}
      </div>
      ${ask('Switch this project to standard CI.')}
      <p>Run <code>mulebox gate status</code> to see whether your workflow asks the node.</p>
      <a href="${url('features')}#smart-ci">Configure smart CI</a>
    </div>
  </div>
  <div class="pair reuse">
    <h3>Two agents, one run</h3>
    <p>When two agents check identical work, the second joins the first. Repeat the same
    check within 24 hours and you can get the earlier result back, failures included.
    Use <code>--again</code> to force a fresh run. Sharded checks always run.</p>
  </div>
  <div class="pair reuse">
    <div>
      <h3>Measured on a real node</h3>
      <p>Before smart CI, GitHub CI took about half the node’s running time.
      On a small project, a related run picked the one test file the change reached in about a second.</p>
    </div>
    <pre class="block" aria-label="A Python project check"><code><strong>$ mulebox check</strong>
mulebox: running on build-1
mulebox: project folder /home/alice/.mulebox/projects/example-app/trees/fix-price-b638321a, 2 files changed
Ran 3 tests in 0.000s
OK
mulebox: cleaning up
mulebox: job job-01M9QGYJ3J5R1PENSPQNPH64QW passed in 1s</code></pre>
  </div>
</div></section>`;
