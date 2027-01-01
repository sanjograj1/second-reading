import { StrictMode, useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { call, show, words, type Check, type Definition, type Result, type Table } from './api'
import './style.css'

function App() {
  const [samples, setSamples] = useState<string[]>([])
  const [live, setLive] = useState(false)
  const [text, setText] = useState('')
  const [result, setResult] = useState<Result>()
  const [definitions, setDefinitions] = useState<Definition[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const loadDefinitions = () => call<Definition[]>('/definitions').then(setDefinitions, () => undefined)
  useEffect(() => {
    call<{ samples: string[]; live: boolean }>('/start').then((s) => { setSamples(s.samples); setLive(s.live) }, (e: Error) => setError(e.message))
    loadDefinitions()
  }, [])

  const run = async (work: () => Promise<Result | void>) => {
    setBusy(true); setError('')
    try { const r = await work(); if (r) setResult(r); await loadDefinitions() } catch (e) { setError((e as Error).message) }
    setBusy(false)
  }
  const ask = (question: string) => { setText(question); run(() => call<Result>('/questions', 'POST', { text: question })) }
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim().length > 2) ask(text.trim()) }

  return (
    <>
      <header><strong>Second Reading</strong><span>Tandem Bikes (made-up data)</span></header>
      <main>
        <form onSubmit={submit}>
          <label htmlFor="question">Ask about the business</label>
          <div className="ask"><input id="question" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} autoComplete="off" /><button className="primary" disabled={busy}>{busy ? 'Reading…' : 'Ask'}</button></div>
          <div className="samples">{!live && <span>This demo knows these questions:</span>}{samples.map((s) => <button type="button" key={s} aria-pressed={s === result?.question} disabled={busy} onClick={() => ask(s)}>{s}</button>)}</div>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        <div aria-live="polite">
          {result?.status === 'cannot_answer' && <section><h1>The data can't answer this</h1><p>{result.reason}</p></section>}
          {result?.status === 'asking' && <Ask key={result.id + result.term} result={result} busy={busy} onChoose={(label, save) => run(() => call<Result>(`/questions/${result.id}/choice`, 'POST', { term: result.term, label, save }))} />}
          {result?.status === 'answered' && <Answer result={result} />}
        </div>
        {definitions.length > 0 && (
          <section className="saved">
            <h2>Saved meanings</h2>
            {definitions.map((d) => (
              <div key={d.term} className="definition">
                <div><b>{words(d.term)}</b><p>{d.meaning}</p><Checks checks={d.checks} /></div>
                <button disabled={busy} onClick={() => run(async () => { await call(`/definitions/${d.term}`, 'DELETE') })}>Remove</button>
              </div>))}
          </section>)}
      </main>
    </>
  )
}

function Ask({ result, busy, onChoose }: { result: Result; busy: boolean; onChoose: (label: string, save: boolean) => void }) {
  const [save, setSave] = useState(true)
  return (
    <section>
      <h1>What do you mean by “{words(result.term!)}”?</h1>
      <p>The answer changes with the meaning, so please pick one.</p>
      <div className="options">{result.options!.map((o) => (
        <button key={o.label} disabled={busy} onClick={() => onChoose(o.label, save)}>
          <span className="figure">{range(o.results)}</span>
          <span><b>{o.label}</b>{o.meaning}</span>
        </button>))}
      </div>
      <label className="check"><input type="checkbox" checked={save} onChange={(e) => setSave(e.target.checked)} />Remember this meaning, if it matches our trusted numbers</label>
      <Skipped result={result} />
    </section>
  )
}

function range(tables: Table[]): string {
  const single = tables.every((t) => t.rows.length === 1 && t.columns.length === 1)
  if (!single) return tables.length === 1 ? `${tables[0].rows.length} rows` : 'It depends'
  const column = tables[0].columns[0]
  const values = tables.map((t) => t.rows[0][0])
  if (values.length === 1) return show(values[0], column)
  const numbers = values.filter((v) => typeof v === 'number')
  return numbers.length === values.length ? `${show(Math.min(...numbers), column)} to ${show(Math.max(...numbers), column)}` : 'It depends'
}

const SOURCE = { chosen: 'you chose this', saved: 'saved meaning', same_either_way: 'the answer is the same either way' }

function Answer({ result }: { result: Result }) {
  const { columns, rows } = result.answer!
  const definition = result.definition
  return (
    <section>
      <h1 className="question">{result.question}</h1>
      {rows.length === 1 && columns.length === 1 ? <p className="answer">{show(rows[0][0], columns[0])}</p> : (
        <div className="scroll"><table><thead><tr>{columns.map((c) => <th key={c}>{words(c)}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{show(v, columns[j])}</td>)}</tr>)}</tbody></table></div>)}
      {result.used!.map((u) => {
        const harmless = result.harmless!.find((h) => h.term === u.term)
        return harmless
          ? <p key={u.term}><b>“{words(u.term)}”</b> could mean {harmless.readings.length} things here ({harmless.readings.map((r) => r.toLowerCase()).join(', ')}). They all give this answer, so there was nothing to ask.</p>
          : <p key={u.term}><b>“{words(u.term)}”</b>: {u.meaning} <span className="soft">({SOURCE[u.source]})</span></p>
      })}
      {definition?.asked_to_save && (definition.saved
        ? <p className="note good">Saved. Next time “{words(definition.term)}” will mean this.</p>
        : <div className="note bad"><p>Used for this answer only. It doesn't match a number you already trust:</p><Checks checks={definition.checks.filter((c) => !c.passed)} /></div>)}
      <Skipped result={result} />
      <details><summary>Show the SQL</summary><pre>{result.sql}</pre></details>
    </section>
  )
}

function Checks({ checks }: { checks: Check[] }) {
  return <ul className="checks">{checks.map((c) => <li key={c.name}>{c.name}: {show(c.expected)}{c.passed ? ' (matches)' : `, but this meaning gives ${show(c.actual)}`}</li>)}</ul>
}

function Skipped({ result }: { result: Result }) {
  return result.skipped?.length ? <p className="soft">Couldn't check: {result.skipped.join(', ')}.</p> : null
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
