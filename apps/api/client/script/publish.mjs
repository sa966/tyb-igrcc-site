#!/usr/bin/env node

import { execSync } from 'child_process';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const bumpType = process.argv[2] || 'patch';

// 1. Build
console.log('🔨 Building...');
execSync('npm run build', { stdio: 'inherit' });

// 2. Bump version
console.log('📈 Bumping version...');
execSync(`npm version ${bumpType}`, { stdio: 'inherit' });

// 3. Publish to npm
console.log('📦 Publishing to npm...');
execSync('npm publish --access=public', { stdio: 'inherit' });

console.log('✅ Done!');
