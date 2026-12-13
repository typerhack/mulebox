import { cpSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { normalize } from 'node:path/posix';
import { marked } from 'marked';
import GithubSlugger from 'github-slugger';
import { parseHTML } from 'linkedom';
import { address, base, files, flow, layout, pages, repo, url } from './layout.js';
import { variants } from './images.js';
import { home } from './home.js';

const read = path => readFileSync(path, 'utf8');
const write = (path, data) => writeFileSync('dist/' + path, data);
const copy = (from, to) => cpSync(from, 'dist/' + to, { recursive: true });
const version = read('../VERSION').trim();
if (!existsSync('og.png')) throw Error('Missing site/og.png. Supply the 1200 x 630 preview image before building.');
mkdirSync('dist', { recursive: true });
copy('og.png', 'og.png');
for (const asset of ['style.css', 'home.css', 'tour.css', 'interactions.js', 'docs.js', 'theme.js']) copy(asset, asset);
copy('../docs/design-system/tokens.css', 'tokens.css');
copy('../docs/images', 'images');
// The standalone favicon and embedded SVG cannot inherit the page's tokens.
const [light, dark] = read('dist/tokens.css').match(/--accent: [^;]+;/g);
write('logo.svg', read('logo.svg').replace('<style>', `<style>
    :root { ${light} }
    @media (prefers-color-scheme: dark) { :root { ${dark} } }`));
copy('node_modules/lucide-static/LICENSE', 'lucide-license.txt');
const fonts = read('../web/src/styles/fonts.css');
for (const [, file] of fonts.matchAll(/url\("(@fontsource-variable\/[^"]+)"\)/g)) {
  copy('node_modules/' + file, file);
  const family = file.split('/files/')[0];
  copy('node_modules/' + family + '/LICENSE', family + '/LICENSE');
}
write('fonts.css', fonts);

// Keep GitHub links for source files and contributor notes outside the guide.
function destination(href) {
  if (/^(https?:|mailto:|#)/.test(href)) return href;
  const [path, hash] = href.split('#');
  const key = path.replace(/\.md$/, '');
  if (Object.hasOwn(pages, key)) return url(key) + (hash ? '#' + hash : '');
  const file = normalize('docs/' + path);
  if (!existsSync('../' + file)) throw Error('Missing file: ' + file);
  return repo + '/blob/main/' + file + (hash ? '#' + hash : '');
}

function description(body) {
  const text = body.querySelector('p').textContent.trim().replace(/\s+/g, ' ');
  if (text.length <= 155) return text;
  return text.slice(0, 155).replace(/\s+\S*$/, '').slice(0, 154) + '…';
}

const search = [];
function render(key) {
  const html = marked.parse(read('../docs/' + key + '.md'));
  const { document } = parseHTML('<html><body>' + html + '</body></html>');
  const body = document.body;
  const slugger = new GithubSlugger();
  for (const link of body.querySelectorAll('a[href]')) {
    link.setAttribute('href', destination(link.getAttribute('href')));
  }
  for (const img of body.querySelectorAll('img')) {
    img.setAttribute('loading', 'lazy');
    const src = img.getAttribute('src');
    const files = variants(src);
    // Keep intentional side-by-side comparisons, such as the two sign-in pages.
    if (files && !img.parentElement.querySelector('img[src="' +
        (src === files.light ? files.dark : files.light) + '"]')) {
      Object.assign(img.dataset, files);
      img.alt = img.alt.replace(/ in the (light|dark) theme$/, '');
      // A picture's media query would override a manual choice.
      img.closest('picture')?.replaceWith(img);
    }
    if (!img.closest('a,picture')) {
      const link = document.createElement('a');
      link.href = img.getAttribute('src');
      img.replaceWith(link);
      link.append(img);
    }
  }
  for (const table of body.querySelectorAll('table')) {
    const wrap = document.createElement('div');
    wrap.className = 'table';
    table.replaceWith(wrap);
    wrap.append(table);
  }
  let section;
  for (const element of body.children) {
    if (/^h[1-6]$/.test(element.localName)) {
      element.id = slugger.slug(element.textContent);
      section = { page: pages[key][0], heading: element.textContent,
        href: url(key) + '#' + element.id, text: '' };
      search.push(section);
    } else if (section) {
      section.text += ' ' + element.textContent.replace(/\s+/g, ' ');
    }
  }
  const headings = [...body.querySelectorAll(key === 'overview' ? 'h2,h3' : 'h2')];
  const article = body.innerHTML.replace('<!-- job-flow -->', flow);
  write(url(key), layout(key, article, headings, version, description(body)));
}

write('index.html', home);
for (const key of Object.keys(pages)) render(key);
write('search.json', JSON.stringify(search));
write('sitemap.xml', `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${files.map(file => `  <url><loc>${address(file)}</loc></url>`).join('\n')}
</urlset>
`);
write('robots.txt', `User-agent: *\nAllow: /\n\nSitemap: ${base}sitemap.xml\n`);
await import('./check.js');
await import('./search-check.js');
await import('./home-check.js');
