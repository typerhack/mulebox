import { existsSync } from 'node:fs';

// An unpaired capture stays in its original palette until its counterpart ships.
export function variants(src) {
  const light = src.replace(/-dark\./, '-light.');
  const dark = src.replace(/-light\./, '-dark.');
  if (light === dark || ![light, dark].every(path => existsSync('../docs/' + path))) return;
  return { light, dark };
}
