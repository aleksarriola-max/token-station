import init, { RelateDb } from './review-runtime/relate.js'
import { loadPyodide } from './review-runtime/pyodide.mjs'

async function resource(path) {
  const response = await fetch(path)
  if (!response.ok) throw new Error('Failed to load ' + path)
  return response
}
function execute(db, statement, params) {
  const result = JSON.parse(db.execute(statement, JSON.stringify(params)))
  if (result.error) throw new Error(result.error)
  return result.rows
}
function identifier(value) {
  if (!/^[A-Za-z_][A-Za-z_0-9]*$/.test(value)) throw new Error('Invalid graph identifier')
  return value
}
const example = new URL(self.location.href).searchParams.get('example')
const replay = ['ousg', 'issuer'].includes(example)
const recovery = new URL(self.location.href).searchParams.get('recovery') ?? ''
const run = new URL(self.location.href).searchParams.get('demoRun') ?? ''
async function boot() {
  const [, python] = await Promise.all([init(), loadPyodide({indexURL:'/review-runtime/'})])
  const workspace = example === 'issuer' ? 'token-station-issuer-example-v1' : replay ? 'token-station-ousg-example-v1' : 'token-station-audits-v1'
  const suffix = replay && /^[a-f0-9-]{36}$/.test(run) ? '-' + run : ''
  const recovered = !replay && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(recovery)
  const db = await RelateDb.open('opfs://' + (recovered ? 'station-recovery-' + recovery : suffix ? example + '-demo' + suffix : workspace))
  if (!execute(db, 'MATCH (m:BrowserSeed) RETURN m.version AS version', {}).length) {
    if (recovered) throw new Error('This recovered workspace is unavailable. Open your main workspace.')
    const { nodes, edges } = await (await resource(replay ? '/ousg-october.json' : '/review-seed.json')).json()
    db.begin()
    try {
      for (const { k, labels, props } of nodes) {
        execute(db, 'CREATE (n:' + labels.map(identifier).join(':') + ') SET n = $props, n.browserKey = $k', { k, props })
      }
      for (const { a, b, kind, props } of edges) {
        execute(db, 'MATCH (a {browserKey:$a}), (b {browserKey:$b}) CREATE (a)-[r:' + identifier(kind) + ']->(b) SET r = $props', { a, b, props })
      }
      execute(db, 'CREATE (:BrowserSeed {version:1})', {})
      db.commit()
    } catch (error) { db.rollback(); throw error }
  }
  self.reviewDb = db
  self.ousgReplay = replay
  if (replay) python.FS.writeFile("/home/pyodide/positions.json", await (await resource("/review-runtime/positions.json")).text())
  for (const name of ['queries','review','switch_audit','dependencies','fee_watch','candidates','browser_review','review_backup','verify_audit_packet']) {
    python.FS.writeFile('/home/pyodide/' + name + '.py', await (await resource('/review-runtime/' + name + '.py')).text())
  }
  python.runPython("import sys, types, json\nsys.modules['relate'] = types.ModuleType('relate')\nfrom browser_review import dispatch")
  return { db, python }
}
const ready = boot()
let queue = Promise.resolve()
self.onmessage = ({data}) => {
  queue = queue.then(async () => {
    try {
      const { db, python } = await ready
      if (!replay && data.path === '/api/workspace-backup' && data.method === 'GET') {
        const backup = python.runPython('from review_backup import export_backup\nfrom browser_review import Connection\njson.dumps(export_backup(Connection()))')
        self.postMessage({id:data.id, result:{backup}})
        return
      }
      if (!replay && data.path === '/api/workspace-restore' && data.method === 'POST') {
        const backup = data.args.backup
        if (typeof backup !== 'string' || backup.length > 16_000_000) throw new Error('Choose a JSON backup up to 16 MB.')
        const workspace = crypto.randomUUID()
        const target = await RelateDb.open('opfs://station-recovery-' + workspace)
        try {
          python.globals.set('restore_db', target)
          python.globals.set('backup_json', backup)
          target.begin()
          try {
            const { restored, error } = JSON.parse(python.runPython('from browser_review import restore_workspace\njson.dumps(restore_workspace(restore_db, backup_json))'))
            if (error) throw new Error(error)
            target.commit()
            self.postMessage({id:data.id, result:{workspace, ...restored}})
          } catch (error) {
            target.rollback()
            throw error
          }
        } finally {
          python.globals.delete('restore_db')
          python.globals.delete('backup_json')
          target.free()
        }
        return
      }
      const write = data.method === 'POST'
      let args = data.args
      let issuerFeedUnavailable = false
      if (!replay && (data.path === '/api/investigate' || data.path === '/api/investigate/monitored' ||
                      (data.path === '/api/candidates/decision' && args.decision === 'accept'))) {
        try {
          const feed = await (await resource('/api/issuer/ousg')).json()
          if (feed.schema !== 1) throw new Error('Invalid issuer review feed.')
          args = { ...args, monitor: feed.ustb_holdings_discovery ?? null }
        } catch {
          args = { ...args, monitor: { attempt: { status: 'unavailable' } } }
        }
      }
      if (data.path === '/api/market-change' && !replay) {
        const observations = await (await resource('/review-runtime/market-history.json')).json()
        if (!Array.isArray(observations)) throw new Error('Invalid market observation history.')
        args = { fund: args.fund, observations }
      }
      if (data.path === '/api/issuer-impact' && !replay) {
        const feed = await (await resource('/api/issuer/ousg')).json()
        const candidate = feed.schema === 1 && feed.candidates?.find(item => item.id === args.id && item.status === 'pending')
        if (!candidate) throw new Error('This publication is no longer pending. Refresh the issuer view.')
        args = { publication: candidate.publication }
      }
      if (data.path === '/api/publications/check') {
        const response = await fetch('/review-runtime/positions.json', { cache: 'no-store' })
        if (!response.ok) throw new Error('Reviewed publications could not be downloaded.')
        args = await response.json()
        if (!Array.isArray(args.positions)) throw new Error('Invalid reviewed publication feed.')
      }
      if (data.path === '/api/regulatory-schedule/approve' && !replay) {
        const feed = await (await resource('/api/issuer/ousg')).json()
        const filing = feed.benji_filing_discovery?.documents?.[args.accession]
        if (feed.schema !== 1 || !filing || filing.sha256 !== args.checksum) {
          throw new Error('The displayed filing does not match the current source. Reload and review it again.')
        }
        args = { filing, reviewer: args.reviewer, reason: args.reason, checked: args.checked, replaces: args.replaces }
      }
      if (data.path === '/api/provider-findings/sync' && !replay) {
        const feed = await (await resource('/api/issuer/ousg')).json()
        if (feed.schema !== 1) throw new Error('Invalid issuer review feed.')
        args = { providerDocuments: feed.provider_documents ?? {} }
      }
      if (data.path === '/api/publications/check' && !replay) {
        try {
          const feed = await (await resource('/api/issuer/ousg')).json()
          if (feed.schema !== 1 || !Array.isArray(feed.approved)) throw new Error('Invalid issuer review feed.')
          args = { ...args, approved: feed.approved, providerDocuments: feed.provider_documents ?? {} }
        } catch {
          issuerFeedUnavailable = true
        }
      }
      python.globals.set('request_json', JSON.stringify([data.method, data.path, args]))
      if (write) db.begin()
      let result
      try {
        result = JSON.parse(python.runPython('json.dumps(dispatch(*json.loads(request_json)))'))
        if (write) db.commit()
      } catch (error) { if (write) db.rollback(); throw error }
      if (issuerFeedUnavailable) result.issuerFeedUnavailable = true
      self.postMessage({id:data.id, result})
    } catch (error) { self.postMessage({id:data.id, error:String(error.message || error)}) }
  })
}

