import { existsSync, readFileSync } from 'node:fs';
import { DOMParser, parseHTML } from 'linkedom';
import { address, base, files } from './layout.js';

const docs = new Map(files.map(file =>
  [file, parseHTML(readFileSync('dist/' + file, 'utf8')).document]));
const errors = [];
const sitemap = new DOMParser().parseFromString(readFileSync('dist/sitemap.xml', 'utf8'), 'text/xml');
const locations = [...sitemap.querySelectorAll('urlset > url > loc')].map(node => node.textContent);
if (locations.length !== files.length) errors.push('Unexpected sitemap size');
if (!existsSync('dist/og.png')) errors.push('Missing preview image');

function checkMetadata(file, head) {
  function check(selector, expected, attr = 'content') {
    const nodes = head.querySelectorAll(selector);
    const value = nodes[0]?.getAttribute(attr);
    if (nodes.length !== 1 || !value?.trim() || (expected !== undefined && value !== expected)) {
      errors.push(file + ' missing or invalid ' + selector);
    }
    return value;
  }
  const description = check('meta[name="description"]');
  if (description?.length > 155) errors.push(file + ' description exceeds 155 characters');
  check('link[rel="canonical"]', address(file), 'href');
  check('meta[name="twitter:card"]', 'summary_large_image');
  const og = (key, value) => check(`meta[property="og:${key}"]`, value);
  og('type', file === 'index.html' ? 'website' : 'article');
  og('site_name', 'mulebox');
  og('title', head.querySelector('title')?.textContent);
  og('description', description);
  og('url', address(file));
  og('image', base + 'og.png');
  og('image:width', '1200');
  og('image:height', '630');
  og('image:alt');
}

for (const [file, doc] of docs) {
  checkMetadata(file, doc.head);
  if (!locations.includes(address(file))) errors.push('Missing sitemap entry for ' + file);
  const ids = [...doc.querySelectorAll('[id]')].map(node => node.id);
  if (new Set(ids).size !== ids.length) errors.push(file + ' has duplicate IDs');
  if (doc.querySelectorAll('main h1').length !== 1) errors.push(file + ' needs one title');
  for (const node of doc.querySelectorAll('[href],[src],[srcset]')) {
    const target = node.getAttribute('href') || node.getAttribute('src') || node.getAttribute('srcset');
    if (/^(https?:|mailto:)/.test(target)) continue;
    const [path, hash] = target.split('#');
    if ((path && !existsSync('dist/' + path)) ||
        (hash && !docs.get(path || file)?.getElementById(decodeURIComponent(hash)))) {
      errors.push(file + ' -> ' + target);
    }
  }
}
if (errors.length) throw Error(errors.join('\n'));
console.log('Checked sitemap, metadata and links on ' + files.length + ' pages');
