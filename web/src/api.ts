export type Cell = string | number | null
export interface Table { columns: string[]; rows: Cell[][] }
export interface Option { label: string; meaning: string; results: Table[] }
export interface Check { name: string; expected: number; actual: number | null; passed: boolean }
export interface Result {
  id: string; question: string; status: 'asking' | 'answered' | 'cannot_answer'; reason?: string; skipped?: string[]
  term?: string; options?: Option[]; answer?: Table; sql?: string
  used?: { term: string; label: string; meaning: string; source: 'chosen' | 'saved' | 'same_either_way' }[]
  harmless?: { term: string; readings: string[] }[]
  definition?: { term: string; label: string; saved: boolean; asked_to_save: boolean; checks: Check[] }
}
export interface Definition { term: string; label: string; meaning: string; sql: string; saved_at: string; checks: Check[] }

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, { method, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
  if (response.status === 204) return undefined as T
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'That did not work. Try rewording the question.')
  return data
}

const isMoney = (column: string) => /revenue|amount|price/.test(column)
export const words = (name: string) => name.replaceAll('_', ' ')
export function show(value: Cell, column = ''): string {
  if (typeof value !== 'number') return value ?? 'None'
  const digits = Number.isInteger(value) ? 0 : 2
  return (isMoney(column) ? '$' : '') + value.toLocaleString('en-CA', { minimumFractionDigits: digits, maximumFractionDigits: 2 })
}
