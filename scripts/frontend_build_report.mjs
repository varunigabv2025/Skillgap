import { mkdir, readFile, readdir, stat, writeFile } from 'node:fs/promises';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const frontend = join(root, '..', 'frontend');
const dist = join(frontend, 'dist');
const output = join(root, '..', 'reports', 'quality', 'frontend_build.json');

async function filesBelow(directory) {
  const files = [];
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) files.push(...await filesBelow(path));
    else files.push(path);
  }
  return files;
}

const files = await filesBelow(dist);
const details = await Promise.all(files.map(async (path) => ({
  path: relative(dist, path).replaceAll('\\', '/'),
  bytes: (await stat(path)).size,
})));
const packageJson = JSON.parse(await readFile(join(frontend, 'package.json'), 'utf8'));
await mkdir(dirname(output), { recursive: true });
await writeFile(output, `${JSON.stringify({
  status: 'built',
  totalBytes: details.reduce((total, file) => total + file.bytes, 0),
  assets: details,
  sourceMapFiles: details.filter((file) => file.path.endsWith('.map')).map((file) => file.path),
  directDependencyCount: Object.keys(packageJson.dependencies ?? {}).length,
  directDevDependencyCount: Object.keys(packageJson.devDependencies ?? {}).length,
}, null, 2)}\n`);
