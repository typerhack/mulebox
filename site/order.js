import { ask } from './agent.js';
import { passing } from './illustrations.js';

export const order = `<section class="band" id="order"><div class="wrap pair">
  <div>
    <h2>Which job goes next?</h2>
    ${ask('Put quick jobs first.')}
    <p>By default, jobs at the same priority run in arrival order.
    With <strong>Quick jobs first</strong>, each long job can be passed at most once,
    and each node can open one extra <strong>quick place</strong> when its slots are full.</p>
  </div>
  ${passing}
</div></section>`;
