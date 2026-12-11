import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { initSync, RelateDb } from '@relate/relate-wasm'
import { loadPyodide } from 'pyodide'

const require = createRequire(import.meta.url)
const width = Number(process.argv[2] ?? 500)
const runs = Number(process.argv[3] ?? 5)
if (!Number.isInteger(width) || width < 1 || !Number.isInteger(runs) || runs < 2) {
  throw new Error('Provide a positive width and at least two runs.')
}
initSync({ module: await readFile(require.resolve('@relate/relate-wasm/relate_bg.wasm')) })
const db = new RelateDb()
const python = await loadPyodide()
python.globals.set('reviewDb', db)
python.globals.set('width', width)
python.globals.set('runs', runs)
python.FS.writeFile('/home/pyodide/dependencies.py', await readFile('graph/dependencies.py', 'utf8'))
console.log(python.runPython(await readFile('scripts/benchmark_wasm.py', 'utf8')))
