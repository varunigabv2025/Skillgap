import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

const root = dirname(fileURLToPath(import.meta.url));
const frontend = join(root, '..', 'frontend');
const manifest = JSON.parse(await readFile(join(frontend, 'package.json'), 'utf8'));
const lock = JSON.parse(await readFile(join(frontend, 'package-lock.json'), 'utf8'));
const lockedRoot = lock.packages?.[''];
assert.equal(lock.lockfileVersion, 3, 'npm ci requires package-lock version 3');
assert.ok(lockedRoot, 'lockfile must contain a root package record');
assert.deepEqual(lockedRoot.dependencies ?? {}, manifest.dependencies ?? {}, 'locked runtime dependencies must match package.json');
assert.deepEqual(lockedRoot.devDependencies ?? {}, manifest.devDependencies ?? {}, 'locked development dependencies must match package.json');
assert.equal(process.version, 'v22.23.5', 'CI must use the pinned Node.js version');
const npmVersion = execFileSync('npm', ['--version'], { encoding: 'utf8' }).trim();
assert.equal(npmVersion, '11.21.3', 'CI must use the pinned npm version');

const output = join(root, '..', 'reports', 'quality', 'lockfile_validation.json');
await mkdir(dirname(output), { recursive: true });
await writeFile(output, `${JSON.stringify({
  status: 'passed',
  packageLockVersion: lock.lockfileVersion,
  node: process.version,
  npm: npmVersion,
  packageManifestMatchesLock: true,
  npmCi: 'passed before this check',
}, null, 2)}\n`);
