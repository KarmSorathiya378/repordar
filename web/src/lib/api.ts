export interface SearchFilters {
  language?: string
  min_stars?: number
  updated_after?: string
}

export interface Understood {
  semantic: string
  keywords: string[]
  filters: SearchFilters
  source: string
}

export interface RepoResult {
  problem?: string
  solution?: string
  field?: string
  starter?: boolean
  full_name: string
  stars: number
  forks?: number
  language: string | null
  description: string
  topics: string[]
  license?: string | null
  pushed_at?: string | null
  bm25_score: number | null
  sem_score: number | null
  rrf: number
  snippet: string
  url: string
}

export interface RepoDetail {
  problem?: string
  solution?: string
  id?: number
  full_name: string
  description: string
  stars: number
  forks: number
  language: string | null
  topics: string[]
  license: string | null
  pushed_at: string | null
  readme: string
  url: string
}

export interface SearchOptions {
  field?: string
  offset?: number
  updated_after?: string
  limit?: number
  min_stars?: number
  language?: string
  sort?: string
}

const BASE = '' // same origin in prod; vite dev proxies /api

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(BASE + path, { signal })
  if (!r.ok) throw new Error(`HTTP ${r.status}`)
  return r.json()
}

export interface SearchResponse {
  correction?: string | null
  total: number
  query: string
  understood: Understood
  results: RepoResult[]
  elapsed_ms: number
}

export interface HealthResponse {
  status: string
  repos: number
}

export interface StatsResponse {
  repos: number
  uptime_sec: number
  total_queries: number
  unique_queries: number
  top_queries: { q: string; count: number }[]
  recent: { q: string; source: string; elapsed: number }[]
}

export interface PopularRepo {
  full_name: string
  stars: number
  description: string
  language: string | null
}

export interface PopularLanguage {
  language: string
  count: number
  pct: number
}

export interface PopularResponse {
  fields: Record<string, number>
  starter: number
  semantic: boolean
  total: number
  popular: PopularRepo[]
  languages: PopularLanguage[]
}

export function apiSearch(q: string, options: SearchOptions = {}, signal?: AbortSignal): Promise<SearchResponse> {
  const params = new URLSearchParams()
  if (q) params.set('q', q)
  for (const [key, value] of Object.entries(options)) {
    if (value != null && value !== '') params.set(key, String(value))
  }
  return get('/api/' + (q ? 'search' : 'discover') + '?' + params, signal)
}

export function apiRepoDetail(name: string): Promise<RepoDetail> {
  return get(`/api/repo?name=${encodeURIComponent(name)}`)
}

export function apiHealth(): Promise<HealthResponse> {
  return get('/api/health')
}

export function apiStats(): Promise<StatsResponse> {
  return get('/api/stats')
}

export function apiPopular(): Promise<PopularResponse> {
  return get('/api/popular')
}
