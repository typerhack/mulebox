import { coordinator, operator, drawer, mini, relay } from './illustrations.js';
import { conversation, localJobs, remoteJobs } from './work.js';
import { runners } from './runners.js';
import { questionsAndProject } from './questions.js';
import { order } from './order.js';
import { assets, footerLogo, icon, metadata, repo, themeToggle, url } from './layout.js';
import { ask, exchange, install } from './agent.js';
import { gate } from './gate.js';
import { tour } from './tour.js';
import { machines } from './machines.js';

const link = (key, text, hash = '') => `<a href="${url(key)}${hash}">${text}</a>`;

export const home = `<!doctype html>
<html lang="en">
<head>
  ${assets}
  ${metadata('index.html', 'mulebox · Remote builds and tests for developers and coding agents',
    'Run builds and tests on your own Linux machines and Macs over SSH. Check uncommitted edits, share a queue with coding agents and reuse full passes in CI.')}
  <link rel="stylesheet" href="home.css">
  <script defer src="interactions.js"></script>
</head>
<body class="home">
<a class="skip" href="#main">Skip to content</a>
<header><div class="bar">
  <a class="brand" href="index.html"><img width="32" height="32" src="logo.svg" alt="">mulebox</a>
  <a class="local" href="#why">Why mulebox</a>
  <a class="local" href="#testing">Smart CI</a>
  <a class="local" href="#dashboard">Dashboard</a>
  ${link('overview', 'Documentation')}
  <a class="repo" href="${repo}">GitHub ${icon('arrow-up-right')}</a>
  ${themeToggle}
</div></header>
<main id="main">
  <section class="hero wrap">
    <div>
      <h1>Move builds and tests off your dev machine.</h1>
      <p>Keep editing while a node you own runs the checks.
      You, your coding agents and GitHub Actions share one queue.</p>
      <strong>How do you want to install mulebox?</strong>
      <div class="actions">
        <a class="primary" href="#agent">${icon('message-square')} With your agent <small>(recommended)</small></a>
        <a href="${url('getting-started')}">${icon('terminal')} By hand</a>
      </div>
      <code class="install">uv tool install mulebox</code>
      <div class="platforms">${icon('monitor')} Use Linux or macOS for your dev machine and nodes.</div>
    </div>
    ${machines}
  </section>
  <section id="agent" class="band"><div class="wrap pair">
    <div>
      <h2>Your agent runs mulebox. You just ask.</h2>
      <p>Your coding agent can set up and run everything below, from your first check
      to the shared queue, CI and remote access. You don’t need to learn the commands.</p>
      ${install}
    </div>
    ${conversation}
  </div></section>
  <section id="why" class="wrap">
    <h2>Two agents, one database port</h2>
    <div class="pair">
      <figure>
        ${localJobs}
        <figcaption><strong>On your dev machine</strong>
          Both agents try to start a database on the same port. Only one can use it,
          and the tests compete with your editor for CPU and memory.</figcaption>
      </figure>
      <figure>
        ${remoteJobs}
        <figcaption><strong>With mulebox</strong>
          Each Compose job gets its own ports on the node. Both databases can run
          at once while your dev machine stays free for editing.</figcaption>
      </figure>
    </div>
  </section>
  <section class="wrap hardware">
    <h2>Which machine can your agent use?</h2>
    <div class="pair spare">
      <div>
        ${drawer}
        <h2>Got an old machine?</h2>
        ${ask('Set up build-1 as my first node.')}
        <p>That old PC under the desk could be your first node.
        Install Ubuntu 24.04 and keep it plugged in and awake. Once it’s set up,
        you can forget it’s there.</p>
        <p>Once it has a fixed address on your network, give your agent its SSH name in the <a href="#agent">setup prompt</a>.</p>
        <p>Any Linux with systemd works. We test on Ubuntu. Your agent checks for Git and Python 3.12
        or newer with venv support.</p>
      </div>
      <div id="mac">
        ${mini}
        <h2>A spare Mac mini for iOS</h2>
        ${ask('Run the iOS check on my Mac mini.')}
        <p>A Mac works as a node too. Let the mini run Xcode builds and simulator tests
        while your dev machine stays free for editing.</p>
        <p>Install the Xcode versions and simulator runtimes you need. Each simulator job
        gets a fresh simulator that mulebox removes even if the tests fail.</p>
        <p>Away from home, your agents can keep Linux jobs running through
        <a href="#away">your relay</a>. mulebox refuses Apple jobs from away because
        a Mac can’t provide the required macOS container. Run Apple builds when you’re
        back on your own network.</p>
        ${link('install', 'Set up a Mac node', '#a-mac-as-a-node')}
      </div>
    </div>
    <div class="pair walkthrough">
      <div>
        <h2>From a spare node to your first check</h2>
        ${ask('Check my uncommitted changes.')}
        ${operator}
      </div>
      <div>
        <ol class="steps">
          <li>${icon('server')}<h3>Connect a node</h3>
            <code>mulebox setup build-1</code>
            <p>Your agent connects to the node by SSH from your dev machine, installs mulebox and tries a first job.</p></li>
          <li>${icon('folder-git-2')}<h3>Open your project</h3>
            <code>mulebox init</code>
            <p>In a Git project with at least one commit, your agent generates
            <code>.mulebox.yml</code> and verifies the commands with <code>mulebox doctor</code>.</p></li>
          <li>${icon('terminal')}<h3>Check your edits</h3>
            <code>mulebox check</code>
            <p>mulebox sends changed files over SSH, including uncommitted edits.
            Your terminal gets the output and exit code just as if you ran the command locally.</p></li>
        </ol>
      </div>
    </div>
    <div class="pair handoff">
      ${coordinator}
      <div>
        <h2>How a job reaches a node</h2>
        <p>Your dev machine sends the job to the coordinator, the one always-on node
        that keeps the queue and job history.</p>
        <p>Each worker asks for work when it has room. The coordinator hands it a job
        that fits. You can start with one node in both roles.</p>
        ${link('how-it-works', 'See how workers get jobs')}
      </div>
    </div>
  </section>
  ${gate}
  ${runners}
  <section class="wrap pair agent-tools">
    <div>
      <h2>Built for coding agents</h2>
      ${ask('Show me this project’s check commands.')}
      <p>Setup installs the Claude Code skill. When it’s out of date, mulebox tells the
      agent to update it. Codex, Cursor and other agents can follow the agent guide.</p>
      <p><code>mulebox contract</code> lists project commands and rules.
      With <code>--json</code> and exit codes, agents can tell a failed test from a job that
      never started. If a supported runner reports zero tests, the check fails by default.</p>
      <p>For long jobs, agents can answer check-ins with <code>mulebox ok</code>.</p>
      ${link('agents', 'Read the agent guide')}
    </div>
    ${exchange}
  </section>
  <section class="wrap pair agent-tools">
    <div>
      <h2>One fair queue across projects</h2>
      ${ask('What’s ahead of my check in the queue?')}
      <p>Agents and GitHub Actions runners share capacity on one node or several.
      Tell your agent <a href="#order">which jobs should go first</a>.</p>
      <p>Your agent can estimate start times with <code>mulebox queue</code>
      when there’s enough history. It can also pause a project or hold a node for you.</p>
      ${ask('Hold the node for my benchmark.')}
    </div>
    <div>
      <h2>Node and project settings</h2>
      ${ask('Use build-1 only as a fallback.')}
      <p>Your agent can choose preferred nodes and keep others as fallbacks.
      It can specify cores and memory per job so the queue knows where each job fits.</p>
      ${ask('Give this project high priority.')}
      <p>Raise a project’s usual place in line or boost a single urgent fix.</p>
      ${link('features', 'Set queue rules', '#you-steer')}
    </div>
  </section>
  ${order}
  ${tour}
  <section class="band"><div class="wrap">
    <h2>What a job gets on the node</h2>
    ${ask('Check that the node is ready for this project.')}
    <div class="steps">
      <div>${icon('layers')}<h3>Separate services</h3>
        <p>Each branch has its own Git worktree. Each Docker Compose job gets its own
        containers, network and ports, so parallel tests can each start a database.</p></div>
      <div>${icon('package')}<h3>Warm caches</h3>
        <p>Reuse package caches per project and keep Playwright browsers on the node
        so the next run can reuse them.</p></div>
      <div>${icon('monitor')}<h3>Pinned toolchains</h3>
        <p>Pin Node.js, pnpm, Python with uv, Go or bun and the node installs the versions you need.
        On a Mac, choose an installed Xcode version.</p></div>
    </div>
    ${link('features', 'Configure job environments', '#real-projects')}
  </div></section>
  <section class="wrap rows">
    <h2>Running on your own hardware</h2>
    <div><h3>What can a job access?</h3>
      <p>For a small team, choose one owner and share only trusted projects. By default, jobs run as the node user and
      Docker access can give them control of the node. On Linux you can isolate a project’s jobs
      in fresh containers. ${link('install', 'Read the security model', '#security-model')}.</p></div>
    <div id="away"><h3>Working away from home?</h3>
      <div>
        ${ask('Set up remote access.')}
        <p>Your home node connects out to a ${link('relay', 'relay on your VPS')} over HTTPS, with no port
        forwarding at home. ${link('away', 'The same commands and the dashboard')} then work from anywhere,
        for as long as you turn it on or until you turn it off. Jobs from away run in containers cut off
        from your home network.</p>
        <p>A job you haven’t allowed from away becomes one question with a link. Answer it with an
        authenticator code and the job starts, if its command is still waiting. After ten minutes, or with
        <code>--detach</code>, send it again. When the relay is off, your dev machine can start it.</p>
      </div></div>
    <div><h3>You stay in control</h3>
      <div>
        <p>At setup your agent asks once for any steps that need a password or <code>sudo</code>.
        For decisions like pairing a device at home, turning on remote access or changing queue rules,
        you enter an authenticator code at your terminal or in the dashboard.</p>
        <p>Revoking a device cuts it off immediately, even during a job. And <code>mulebox off</code> stops
        all of mulebox on a machine until you ${link('install', 'turn it on again', '#turn-mulebox-off-and-on')}.</p>
      </div></div>
    <div><div><h3>Can the relay read my code?</h3>
        ${relay}
      </div>
      <div>
        <p>The connection is encrypted from your dev machine to the coordinator, so the relay can’t read your code or results.
        It can see ${link('away', 'which machines connect, when and how much', '#what-the-relay-can-see')}.
        A post-quantum key exchange helps protect them even if someone records the traffic
        today and tries to decrypt it years later.</p>
        <p><a href="${repo}/blob/main/docs/design.md#post-quantum-the-users-decision-2026-12-06">How the key exchange works</a></p>
      </div></div>
    <div><h3>Power cut or failed upgrade?</h3>
      <p>After restart, queued jobs run in turn. Interrupted jobs stay marked for you to rerun.
      Upgrades roll back if a service stops or the worker loses its coordinator during the trial period.</p></div>
  </section>
  <section class="band"><div class="wrap">
    <h2>When does mulebox make sense?</h2>
    <div class="steps">
      <div><h3>Running locally</h3><p>For a quick test and a single agent, staying local
      takes no setup. A node earns its place when parallel builds slow down your dev machine.</p></div>
      <div><h3>GitHub-hosted CI alone</h3><p>GitHub manages the runners for you.
      mulebox needs a node you maintain, but you can test uncommitted work before pushing.</p></div>
      <div><h3>SSH or a bare runner</h3><p>A script can send a command, and a runner can take
      a CI job. When both need the same resources, mulebox coordinates them and tracks
      each job’s place, log and result.</p></div>
    </div>
  </div></section>
  ${questionsAndProject}
  <section class="start wrap">
    <div>
      <h2>Start with one node</h2>
      <p>Give your agent the SSH name of a Linux PC or Mac and ask for a passing check.
      ${link('install', 'Check the requirements', '#requirements')}.</p>
    </div>
    <a class="primary" href="#agent">${icon('message-square')} Get the setup prompt</a>
  </section>
</main>
<footer class="wrap">
  ${footerLogo}
  <a href="#faq">Frequently asked questions</a>
  ${link('setup', 'Installation')}
  ${link('overview', 'Documentation')}
  <a href="${repo}">GitHub ${icon('arrow-up-right')}</a>
</footer>
</body></html>`;
