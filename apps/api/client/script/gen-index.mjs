import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { Project } from 'ts-morph';

// Derive __dirname equivalent for ES modules
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Define the directory path
const dir = path.join(__dirname, '..', 'typescript');

function getAllTsFiles(dirPath, baseDir = dir) {
  const files = [];
  const items = fs.readdirSync(dirPath);
  
  for (const item of items) {
    const fullPath = path.join(dirPath, item);
    const stat = fs.statSync(fullPath);
    
    if (stat.isDirectory()) {
      files.push(...getAllTsFiles(fullPath, baseDir));
    } else if (item.endsWith('.ts') && item !== 'index.ts') {
      const relativePath = path.relative(baseDir, fullPath);
      files.push({
        fullPath,
        relativePath: relativePath.replace(/\\/g, '/'), // Normalize path separators
        fileName: item,
        baseName: path.basename(item, '.ts')
      });
    }
  }
  
  return files;
}

try {
  // Initialize ts-morph project
  const project = new Project();
  project.addSourceFilesAtPaths(`${dir}/**/*.ts`);

  // Get all .ts files recursively, excluding index.ts and node_modules
  const files = getAllTsFiles(dir).filter(file => 
    !file.relativePath.includes('node_modules') && 
    !file.relativePath.includes('script/')
  );

  if (files.length === 0) {
    console.warn('⚠️ No .ts files found in the types directory');
    fs.writeFileSync(path.join(dir, 'index.ts'), '', 'utf8');
    console.log('✅ index.ts created (empty due to no .ts files)');
    process.exit(0);
  }

  // Generate export statements for each file
  const exports = files
    .map(file => {
      const sourceFile = project.getSourceFile(file.fullPath);
      if (!sourceFile) return null;

      // Get all exported interfaces, excluding MessageFns and utility types
      const interfaces = sourceFile
        .getInterfaces()
        .filter(i => i.isExported() && 
                    i.getName() !== 'MessageFns' && 
                    i.getName() !== 'DeepPartial' && 
                    i.getName() !== 'Exact')
        .map(i => i.getName());

      if (interfaces.length === 0) return null;

      // Generate export statement with correct relative path
      const importPath = file.relativePath.replace('.ts', '');
      return `export { ${interfaces.join(', ')} } from './${importPath}';`;
    })
    .filter(Boolean) // Remove null entries (files with no qualifying interfaces)
    .sort() // Sort exports alphabetically for consistency
    .join('\n');

  // Write to index.ts
  const outputPath = path.join(dir, 'index.ts');
  const content = exports + (exports ? '\n' : '');
  fs.writeFileSync(outputPath, content, 'utf8');

  console.log('✅ index.ts updated successfully with exports from', files.length, 'files');
} catch (error) {
  console.error('❌ Error updating index.ts:', error.message);
  process.exit(1);
}
