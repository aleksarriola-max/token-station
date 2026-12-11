import { cp, mkdir, readFile, readdir, writeFile } from 'node:fs/promises'

const output = 'dist/review-runtime'
await mkdir(output, { recursive: true })
for (const name of ['relate.js','relate_bg.wasm','snippets']) {
  await cp('node_modules/@relate/relate-wasm/' + name, output + '/' + name, { recursive: true })
}
for (const name of ['pyodide.mjs','pyodide.asm.mjs','pyodide.asm.wasm','python_stdlib.zip','pyodide-lock.json']) {
  await cp('node_modules/pyodide/' + name, output + '/' + name)
}
for (const name of ['queries','review','switch_audit','dependencies','fee_watch','candidates','browser_review','review_backup','verify_audit_packet']) {
  await cp('graph/' + name + '.py', output + '/' + name + '.py')
}

await cp('data/curated/fund-links.json', output + '/positions.json')
const metricFiles = (await readdir('data/snapshots')).filter(name => /^\d{4}-\d{2}-\d{2}-metrics\.json$/.test(name)).sort()
const snapshots = await Promise.all(metricFiles.map(async name => JSON.parse(await readFile('data/snapshots/' + name, 'utf8'))))
await writeFile(output + '/market-history.json', JSON.stringify(snapshots.flatMap(snapshot => snapshot.rows)))
