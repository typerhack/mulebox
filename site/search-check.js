import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { parseHTML } from 'linkedom';

const read = file => readFileSync('dist/' + file, 'utf8');
const { document, window } = parseHTML(read('overview.html'));
document.querySelector('.toc').remove(); // No layout for scroll tracking in linkedom.
const dialog = document.querySelector('dialog');
const input = dialog.querySelector('input');

// linkedom has no native modal or text selection.
dialog.showModal = () => { dialog.open = true; };
dialog.close = () => { dialog.open = false; };
input.select = () => {};
const fetch = async file => ({ json: () => JSON.parse(read(file)) });
runInNewContext(read('docs.js'), { document, fetch, navigator: {} });

for (const query of ['mulebox check related', 'mulebox gate', 'mulebox passed']) {
  await document.querySelector('#search').onclick();
  assert.equal(dialog.open, true);
  input.value = query;
  input.oninput();
  const hrefs = [...document.querySelectorAll('#results a')].map(link => link.href);
  assert.ok(hrefs.includes('commands.html#related-tests-and-smart-ci'), `${query}: ${hrefs}`);
  const escape = new window.Event('keydown', { bubbles: true, cancelable: true });
  escape.key = 'Escape';
  input.dispatchEvent(escape);
  assert.equal(escape.defaultPrevented, true);
  assert.equal(dialog.open, false);
}
