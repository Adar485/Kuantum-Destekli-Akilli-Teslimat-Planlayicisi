import ts from 'typescript';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
const directory = path.resolve('../work/unit-tests');
fs.mkdirSync(directory, { recursive: true });
const options = {
  target: ts.ScriptTarget.ES2022,
  module: ts.ModuleKind.CommonJS,
  moduleResolution: ts.ModuleResolutionKind.Node10,
  esModuleInterop: true,
  skipLibCheck: true,
  strict: true,
  outDir: directory,
  rootDir: path.resolve('.'),
};
const entries = fs
  .readdirSync('tests')
  .filter((f) => f.endsWith('.test.ts'))
  .map((f) => path.resolve('tests', f));
const program = ts.createProgram(entries, options);
const emitted = program.emit();
const diagnostics = ts.getPreEmitDiagnostics(program).concat(emitted.diagnostics);
if (diagnostics.some((d) => d.category === ts.DiagnosticCategory.Error)) {
  console.error(
    ts.formatDiagnosticsWithColorAndContext(diagnostics, {
      getCanonicalFileName: (f) => f,
      getCurrentDirectory: () => process.cwd(),
      getNewLine: () => '\n',
    }),
  );
  process.exit(1);
}
const result = spawnSync(
  process.execPath,
  [
    '--test',
    ...entries.map((f) => path.join(directory, 'tests', path.basename(f).replace(/\.ts$/, '.js'))),
  ],
  { stdio: 'inherit' },
);
process.exit(result.status ?? 1);
