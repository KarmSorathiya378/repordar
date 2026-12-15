import { useEffect, useRef, useState } from 'react'
import {
  Activity, ArrowDownWideNarrow, ArrowRight, Bookmark, Boxes, Brain, Check, ChevronDown,
  ChevronLeft, ChevronRight, CircleHelp, Code2, Compass, Download, Gamepad2, Globe, LayoutGrid,
  List, Loader2, Moon, Palette, Search, Shuffle, SlidersHorizontal, Sparkles, Sun, Trophy, X, Zap,
} from 'lucide-react'
import { apiPopular, apiSearch, apiStats, type PopularResponse, type RepoResult, type SearchResponse, type StatsResponse } from './lib/api'
import { Dialog } from './components/Dialog'
import { TopicRadar } from './components/TopicRadar'
import { RepoCard } from './components/RepoCard'
import { RepoDrawer } from './components/RepoDrawer'

const pageSize = 12
const source = 'https://github.com/KarmSorathiya378/repordar'
const reportSearch = source + '/issues/new?template=search-feedback.yml'
const tabs = [['discover', 'Discover', Compass], ['top', 'Top starred', Trophy], ['saved', 'Saved', Bookmark]] as const
const subjects = [
  ['', 'All topics', Boxes], ['AI & ML', 'AI & ML', Brain], ['Developer tools', 'Dev tools', Code2],
  ['Design', 'Design', Palette], ['Productivity', 'Productivity', Zap], ['Games', 'Games', Gamepad2], ['Web', 'Web', Globe],
] as const
const examples = ['Automate Instagram DMs', 'Back up photos', 'Transcribe audio']
const defaults = { tab: 'discover', q: '', field: '', language: '', stars: '', after: '', sort: 'rrf', page: '1' }
type View = typeof defaults
type Popup = 'topics' | 'filters' | 'help' | 'stats' | 'clear' | 'quick'
const keys = Object.keys(defaults) as (keyof View)[]

function readView(): View {
  const params = new URLSearchParams(location.search)
  const result = { ...defaults }
  keys.forEach(k => { result[k] = params.get(k) || defaults[k] })
  if (!tabs.some(t => t[0] === result.tab)) result.tab = 'discover'
  if (!['rrf','stars','updated','sem','bm25'].includes(result.sort)) result.sort = 'rrf'
  if (!/^[1-9]\d{0,6}$/.test(result.page)) result.page = '1'
  return result
}

function read<T,>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem(key) || 'null') ?? fallback }
  catch { return fallback }
}

function write(key: string, value: string) {
  try { localStorage.setItem(key, value) } catch { /* Keep session state in private browsing. */ }
}

function exportMarkdown(items: RepoResult[], saved: boolean) {
  const title = saved ? 'Saved repositories' : 'Repository results'
  const body = items.map(item => [
    '## [' + item.full_name + '](https://github.com/' + item.full_name + ')',
    [item.stars.toLocaleString() + ' stars', item.language, item.license].filter(Boolean).join(' · '),
    item.problem && '**Use case** ' + item.problem.replace(/</g, '&lt;'),
    item.description?.replace(/</g, '&lt;'),
    item.snippet && '> ' + item.snippet.replace(/</g, '&lt;'),
    '`git clone https://github.com/' + item.full_name + '.git`',
  ].filter(Boolean).join('\n\n')).join('\n\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['# RepoRadar · ' + title + '\n\n' + body], { type: 'text/markdown' }))
  link.download = saved ? 'reporadar-saved.md' : 'reporadar-results.md'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export default function App() {
  const [view, setView] = useState(readView)
  const [input, setInput] = useState(view.q)
  const [popular, setPopular] = useState<PopularResponse | null>(null)
  const [stats, setStats] = useState<StatsResponse | null>(null)
  const [saved, setSaved] = useState<RepoResult[]>(() => {
    const data = read<RepoResult[]>('repordar_bookmarks', [])
    return Array.isArray(data) ? data.filter(r => r?.full_name) : []
  })
  const [light, setLight] = useState(() => {
    try { return localStorage.getItem('repordar_theme') === 'light' } catch { return false }
  })
  const [list, setList] = useState(() => read('repordar_list', false))
  const [selected, setSelected] = useState<RepoResult | null>(null)
  const [dialog, setDialog] = useState<Popup | null>(null)
  const [quick, setQuick] = useState('')
  const [draft, setDraft] = useState(view)
  const [response, setResponse] = useState<SearchResponse | null>(null)
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)
  const [loading, setLoading] = useState(true)
  const [recent, setRecent] = useState<string[]>(() => {
    const previous = read<string[]>('repordar_recent', [])
    return Array.isArray(previous) ? previous.filter(r => typeof r === 'string') : []
  })
  const results = useRef<HTMLElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const isSaved = view.tab === 'saved'
  const top = view.tab === 'top'
  const page = Number(view.page)
  const fields = Object.keys(popular?.fields ?? {})
  const more = view.field && !subjects.some(item => item[0] === view.field)
  const filterCount = [view.language, view.stars, view.after].filter(Boolean).length

  useEffect(() => {
    document.documentElement.classList.toggle('dark', !light)
    write('repordar_theme', light ? 'light' : 'dark')
  }, [light])
  useEffect(() => write('repordar_bookmarks', JSON.stringify(saved)), [saved])
  useEffect(() => write('repordar_list', JSON.stringify(list)), [list])
  useEffect(() => {
    apiPopular().then(setPopular).catch(() => setPopular(null))
  }, [retry])
  useEffect(() => {
    if (dialog === 'stats') apiStats().then(setStats).catch(() => setStats(null))
  }, [dialog])
  useEffect(() => {
    function back() {
      const next = readView()
      setView(next)
      setInput(next.q)
      setDialog(null)
      setSelected(null)
    }
    function key(e: KeyboardEvent) {
      if (e.defaultPrevented || document.querySelector('dialog[open]')) return
      const typing = e.target instanceof HTMLElement && e.target.matches('input, select, textarea, [contenteditable]')
      if (((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') || (e.key === '/' && !typing)) {
        e.preventDefault()
        setQuick('')
        setDialog('quick')
      }
    }
    window.addEventListener('popstate', back)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('popstate', back)
      window.removeEventListener('keydown', key)
    }
  }, [])
  useEffect(() => {
    if (isSaved) return
    const request = new AbortController()
    setLoading(true)
    setError(false)
    apiSearch(view.q, {
      field: view.field, language: view.language, min_stars: view.stars ? Number(view.stars) : undefined,
      updated_after: view.after, sort: top ? 'stars' : view.sort, limit: pageSize, offset: (page-1)*pageSize,
    }, request.signal).then(data => {
      if (!request.signal.aborted) setResponse(data)
    }).catch(() => {
      if (!request.signal.aborted) setError(true)
    }).finally(() => {
      if (!request.signal.aborted) setLoading(false)
    })
    return () => request.abort()
  }, [view, retry, isSaved, page, top])

  function navigate(changes: Partial<View>, scroll: 'top' | 'results' | 'stay' = 'stay') {
    const next = { ...view, page: '1', ...changes }
    const params = new URLSearchParams()
    keys.forEach(k => { if (next[k] !== defaults[k]) params.set(k, next[k]) })
    const url = location.pathname + (params.size ? '?' + params.toString() : '')
    if (url !== location.pathname + location.search) history.pushState(null, '', url)
    setView(next)
    setInput(next.q)
    setSelected(null)
    setDialog(null)
    if (scroll === 'top') window.scrollTo(0, 0)
    if (scroll === 'results') requestAnimationFrame(() => results.current?.scrollIntoView({block: 'start'}))
  }

  function run(value: string, reset = false) {
    const q = value.trim().slice(0, 500)
    if (q) {
      const history = [q, ...recent.filter(r => r !== q)].slice(0, 6)
      setRecent(history)
      write('repordar_recent', JSON.stringify(history))
    }
    navigate({ ...(reset || top || isSaved ? defaults : {}), ...(!q ? { sort: 'rrf' } : {}), q }, 'top')
  }

  function toggle(repo: RepoResult) {
    setSaved(previous => previous.some(r => r.full_name === repo.full_name)
      ? previous.filter(r => r.full_name !== repo.full_name) : [repo, ...previous])
  }

  const local = saved.filter(r => [r.full_name, r.problem, r.description, r.language, ...(r.topics || [])]
    .join(' ').toLowerCase().includes(view.q.toLowerCase()))
  const repos = isSaved ? local : response?.results || []
  const total = isSaved ? repos.length : response?.total ?? 0
  const pending = !isSaved && loading
  const failed = !isSaved && error
  const inferred = !pending && response?.query === view.q ? response.understood.filters : undefined
  const searchTitle = isSaved ? 'Saved repositories' : top ? 'Top starred' : view.q ? 'Search results' : view.field || 'Discover projects'

  return (
    <>
      <header className="mast">
        <div className="wrap navbar">
          <button className="brand" onClick={() => navigate(defaults, 'top')}>
            <img src="/radar.svg" width="35" height="35" alt=""/>RepoRadar
          </button>
          <nav aria-label="Main navigation">
            {tabs.map(([id,label,Icon]) => <button key={id} aria-current={view.tab === id ? 'page' : undefined}
              onClick={() => navigate({ ...defaults, tab: id }, 'top')}>
              <Icon size={17}/>{label}{id === 'saved' && saved.length > 0 && <small>{saved.length}</small>}
            </button>)}
          </nav>
          <div className="tools">
            <button className="square" aria-label="Index activity" title="Index activity" onClick={() => setDialog('stats')}><Activity size={19}/></button>
            <button className="square" aria-label="Help and API" title="Help and API" onClick={() => setDialog('help')}><CircleHelp size={19}/></button>
            <button className="square" aria-label={light ? 'Use dark theme' : 'Use light theme'} onClick={() => setLight(!light)}>
              {light ? <Moon size={19}/> : <Sun size={19}/>}
            </button>
            <a className="source" href={source} target="_blank" rel="noreferrer" aria-label="RepoRadar source on GitHub">
              <svg width="21" height="21" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .3a12 12 0 0 0-3.79 23.39c.6.11.82-.26.82-.58V21c-3.34.73-4.04-1.42-4.04-1.42-.55-1.39-1.34-1.76-1.34-1.76-1.09-.75.08-.73.08-.73 1.21.08 1.84 1.24 1.84 1.24 1.07 1.83 2.81 1.3 3.49.99.11-.78.42-1.3.76-1.6-2.66-.3-5.46-1.34-5.46-5.93 0-1.31.47-2.38 1.24-3.22-.12-.3-.54-1.52.12-3.17 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.29-1.55 3.3-1.23 3.3-1.23.66 1.65.24 2.87.12 3.17a4.64 4.64 0 0 1 1.24 3.22c0 4.61-2.8 5.62-5.47 5.92.43.37.81 1.1.81 2.22v3.33c0 .32.22.7.83.58A12 12 0 0 0 12 .3Z"/></svg>
            </a>
          </div>
        </div>
      </header>
      <main>
        {!isSaved && !top && <section className={'hero' + (view.q ? ' compact' : '')}>
          <div className="wrap discovery">
          <div className="hero-content">
            {!view.q && <>
              <h1>What do you want to solve?</h1>
              <p>{popular ? <>Search <strong>{popular.total.toLocaleString()}</strong> GitHub projects across <strong>{fields.length}</strong> topics in your own words.</> : 'Find GitHub projects by describing a problem in your own words.'}</p>
            </>}
            <form className="searchbox" role="search" onSubmit={e => { e.preventDefault(); if (input.trim() || view.q) run(input); else inputRef.current?.focus() }}>
              <Search className="magnify" size={23}/>
              <input aria-label="Search repositories" type="text" ref={inputRef} maxLength={500} value={input}
                onChange={e => setInput(e.target.value)} placeholder="Describe a task or paste a GitHub URL" />
              {input || view.q ? <button className="square" type="button" aria-label="Clear search" onClick={() => {
                if (view.q) run(''); else setInput('')
                inputRef.current?.focus()
              }}><X size={18}/></button> :
                <button className="shortcut" type="button" aria-label="Quick search" onClick={() => { setQuick(''); setDialog('quick') }}>
                  {/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} K
                </button>}
              <button className="primary search-button" aria-label="Search"><span>Search</span>{pending && view.q ? <Loader2 className="spin" size={18}/> : <ArrowRight size={18}/>}</button>
            </form>
            {!view.q && <div className="examples">
              <span>Try</span>{examples.map(q => <button key={q} onClick={() => run(q,true)}>{q}</button>)}
              <button className="random" onClick={() => {
                const pool = fields.filter(f => f !== view.field)
                if (pool.length) navigate({ ...defaults, field: pool[Math.floor(Math.random()*pool.length)] }, 'results')
                else run(examples[Math.floor(Math.random()*examples.length)], true)
              }}><Shuffle size={15}/>Surprise me</button>
            </div>}
          </div>
          {!view.q && popular && <TopicRadar fields={popular.fields} select={field => navigate({ field }, 'results')}/>}
          </div>
        </section>}

        <section className={'wrap catalog' + (top || isSaved ? ' standalone' : '')} ref={results} aria-label={searchTitle}>
          <div className="catalog-head">
            <div className="title-line">
              <h2>{searchTitle}</h2>
              {!pending && !failed && <span className="count" aria-live="polite">{total.toLocaleString()}</span>}
            </div>
            <div className="actions">
              {isSaved ? <>
                <form className="find-saved" onSubmit={e => { e.preventDefault(); navigate({ q: input.trim() }) }}>
                  <input className="control" type="search" aria-label="Find saved projects" placeholder="Find saved projects" value={input}
                    onChange={e => { setInput(e.target.value); if (!e.target.value) navigate({ q: '' }) }}/>
                </form>
                {saved.length > 0 && <button className="control" onClick={() => setDialog('clear')}>Clear all</button>}
              </> : <>
                <button className="control" aria-pressed={filterCount > 0} onClick={() => { setDraft(view); setDialog('filters') }}>
                  <SlidersHorizontal size={16}/> Filters {filterCount || ''}
                </button>
                {!top && <label className="control sort"><ArrowDownWideNarrow size={16}/>
                  <select aria-label="Sort repositories" value={view.sort} onChange={e => navigate({ sort: e.target.value })}>
                    <option value="rrf">{view.q ? 'Relevance' : 'Recommended'}</option>
                    <option value="stars">Most stars</option><option value="updated">Last updated</option>
                    {view.q && <option value="bm25">Keywords</option>}
                    {view.q && popular?.semantic && <option value="sem">Semantic</option>}
                  </select><ChevronDown size={14}/>
                </label>}
              </>}
              {(view.q || isSaved) && !pending && !failed && repos.length > 0 &&
                <button className="control export" title="Export displayed projects as Markdown" aria-label="Export displayed projects as Markdown"
                  onClick={() => exportMarkdown(repos, isSaved)}><Download size={16}/></button>}
              <div className="layout">
                <button className="square" aria-label="Grid view" aria-pressed={!list} onClick={() => setList(false)}><LayoutGrid size={16}/></button>
                <button className="square" aria-label="List view" aria-pressed={list} onClick={() => setList(true)}><List size={18}/></button>
              </div>
            </div>
          </div>

          {!isSaved && <div className="topics" aria-label="Topics">
            {subjects.filter(([id]) => !id || !popular || popular.fields[id]).map(([id,label,Icon]) => (
              <button key={id} aria-pressed={id === view.field} onClick={() => navigate({ field: id })}><Icon size={16}/>{label}</button>
            ))}
            <button aria-pressed={!!more} onClick={() => setDialog('topics')}>{more ? view.field : 'More'} <ChevronDown size={15}/></button>
          </div>}
          {!isSaved && (view.q || filterCount > 0) && <div className="applied">
            {response?.correction && !pending && !failed && <span>Matched “{response.correction}”</span>}
            {view.q && !pending && !failed && response && <span>{response.elapsed_ms} ms</span>}
            {[view.language || inferred?.language, (view.stars || inferred?.min_stars) ? (view.stars || inferred?.min_stars) + '+ stars' : '',
              view.after || inferred?.updated_after ? 'Updated since ' + (view.after || inferred?.updated_after) : ''].filter(Boolean).map(label => <span key={label}>{label}</span>)}
            {(filterCount > 0 || view.field) && <button className="link" onClick={() => navigate({ ...defaults, q: view.q, tab: view.tab })}>Reset filters</button>}
            {view.q && !pending && !failed && repos.length > 0 &&
              <a className="link" href={reportSearch} target="_blank" rel="noreferrer">Report search results ↗</a>}
          </div>}

          {failed ? <div className="empty" role="alert"><h3>Couldn’t load projects</h3><p>Check your connection and try again.</p>
            <button className="control" onClick={() => setRetry(n => n+1)}>Try again</button></div>
          : pending ? <div className="repo-grid" role="status" aria-label="Loading repositories">
            {[0,1,2].map(i => <div key={i} className="skeleton"/>)}</div>
          : !repos.length ? <div className="empty">
            <Sparkles/><h3>{isSaved && !saved.length ? 'Your collection starts here' : 'No matching projects'}</h3>
            <p>{isSaved && !saved.length ? 'Use the bookmark on any repository to save it here.' : 'Try a different phrase or clear your filters.'}</p>
            {!isSaved && <p><a className="link" href={reportSearch} target="_blank" rel="noreferrer">Report a missing project ↗</a></p>}
            <button className="control" onClick={() => navigate({ ...defaults, tab: isSaved && saved.length ? 'saved' : 'discover' }, 'top')}>
              {isSaved && saved.length ? 'Show all saved' : 'Explore repositories'}</button>
          </div>
          : <div className={'repo-grid' + (list ? ' rows' : '')}>
            {repos.map((repo,i) => <RepoCard key={repo.full_name} repo={repo} inspect={() => setSelected(repo)}
              toggle={() => toggle(repo)} saved={saved.some(r => r.full_name === repo.full_name)}
              rank={top ? (page-1)*pageSize+i+1 : undefined} topic={topic => run(topic, true)}/>)}
          </div>}
          {!pending && !failed && !isSaved && total > pageSize && <div className="pagination">
            <button className="control" disabled={page === 1} onClick={() => navigate({ page: String(page-1) }, 'results')}><ChevronLeft size={16}/>Previous</button>
            {page} / {Math.ceil(total/pageSize)}
            <button className="control" disabled={page*pageSize >= total} onClick={() => navigate({ page: String(page+1) }, 'results')}>Next<ChevronRight size={16}/></button>
          </div>}
        </section>
      </main>
      <footer className="wrap">
        <button onClick={() => setDialog('stats')}><Activity size={16}/>{popular ? popular.total.toLocaleString() + ' projects across ' + fields.length + ' fields' : 'Index activity'}</button>
        <button onClick={() => setDialog('help')}>How it works & API</button>
        <a href={reportSearch} target="_blank" rel="noreferrer">Search feedback ↗</a>
        <a href={source} target="_blank" rel="noreferrer">Source code ↗</a>
      </footer>

      {selected && <RepoDrawer repo={selected} onClose={() => setSelected(null)} onTopicClick={topic => run(topic,true)}/>}
      {dialog === 'topics' && <Dialog title="Browse all topics" close={() => setDialog(null)}>
        <div className="field-grid">{fields.sort().map(field => <button className="control" key={field} aria-pressed={view.field === field}
          onClick={() => navigate({ field })}>{field}<small>{popular?.fields[field]}</small></button>)}</div>
      </Dialog>}
      {dialog === 'quick' && <Dialog title="Quick search" close={() => setDialog(null)}>
        <form className="quick" onSubmit={e => {e.preventDefault(); if (quick.trim()) run(quick,true)}}>
          <input className="control" autoFocus maxLength={500} aria-label="Quick query" placeholder="Search by name, topic or problem" value={quick} onChange={e => setQuick(e.target.value)}/>
          <button className="primary" aria-label="Run quick search"><Search size={18}/></button>
        </form>
        <p>{recent.length ? 'Recent searches and suggestions' : 'Suggestions'}</p>
        <div className="field-grid">
          {[...new Set([...recent, ...examples, 'Offline maps', 'Music notation', 'PDF invoice parser'])].filter(t => t.toLowerCase().includes(quick.toLowerCase())).map(t =>
            <button className="control" key={t} onClick={() => run(t,true)}>{t}</button>)}
        </div>
        {recent.length > 0 && <button className="link" onClick={() => { setRecent([]); write('repordar_recent', '[]') }}>Clear recent searches</button>}
      </Dialog>}
      {dialog === 'filters' && <Dialog title="Filter repositories" close={() => setDialog(null)}>
        <form className="filter-form" onSubmit={e => { e.preventDefault(); navigate({ language: draft.language, stars: draft.stars, after: draft.after }) }}>
          <label>Language<select aria-label="Language" className="control" value={draft.language} onChange={e => setDraft({...draft, language:e.target.value})}>
            <option value="">Any language</option>
            {popular?.languages.map(l => <option key={l.language} value={l.language}>{l.language} ({l.count})</option>)}
          </select></label>
          <label>Minimum stars<input type="number" className="control" min="0" step="1" placeholder="Any" value={draft.stars} onChange={e => setDraft({...draft, stars:e.target.value})}/></label>
          <label>Updated since<input type="date" className="control" value={draft.after} onChange={e => setDraft({...draft, after:e.target.value})}/></label>
          <div className="info-row"><button type="button" className="control" onClick={() => setDraft(defaults)}>Reset</button>
            <button className="primary"><Check size={16}/>Apply filters</button></div>
        </form>
      </Dialog>}
      {dialog === 'clear' && <Dialog title="Clear saved repositories?" close={() => setDialog(null)}>
        <p>This will remove all {saved.length} bookmarks from this browser.</p>
        <div className="info-row"><button className="control" onClick={() => setDialog(null)}>Cancel</button>
          <button className="primary" onClick={() => { setSaved([]); setDialog(null) }}>Remove all</button></div>
      </Dialog>}
      {dialog === 'stats' && <Dialog title="Index activity" close={() => setDialog(null)}>
        <h3>{popular?.total.toLocaleString() ?? '—'} indexed repositories</h3>
        <p>{popular && (popular.total-popular.starter).toLocaleString()} crawled · {popular?.starter} starter projects · {fields.length} fields</p>
        <p>{popular?.semantic ? 'Semantic and keyword search' : 'Keyword search'}{stats && ' · ' + stats.total_queries + ' searches · ' + stats.unique_queries + ' unique · ' + Math.floor(stats.uptime_sec/60) + ' min online'}</p>
        {popular?.languages.slice(0,8).map(lang => <div className="bar" key={lang.language}>
          <span>{lang.language}</span><progress max="100" value={lang.pct}/><span>{lang.count}</span></div>)}
        <button className="link" onClick={() => setDialog('topics')}>Browse all fields →</button>
      </Dialog>}
      {dialog === 'help' && <Dialog title="How RepoRadar works" close={() => setDialog(null)}>
        <p>Describe a task, enter an owner/repo, or paste a GitHub repository URL. Press / or Ctrl/⌘ K for quick search.</p>
        <h3>Where do projects come from?</h3>
        <p>RepoRadar indexes public GitHub projects. The crawler rotates through topics and also looks for projects with no topic tags. Counts reflect the last catalog snapshot.</p>
        <h3>How are results ranked?</h3>
        <p>Search matches related words against project names, use cases, descriptions, topics and available README text. Use cases come from project metadata. Try “pdf parser in Python” or “music 500+ stars”.</p>
        <h3>Where is my data?</h3>
        <p>Bookmarks and recent searches stay in this browser. The server keeps query statistics in memory. Configuring Groq enables remote parsing for longer queries.</p>
        <h3>REST API</h3>
        <p><a className="link" target="_blank" rel="noreferrer" href="/api/search?q=offline+maps">GET /api/search?q=offline+maps</a></p>
        <p><a className="link" target="_blank" rel="noreferrer" href={source+'#readme'}>Setup and API reference ↗</a></p>
      </Dialog>}
    </>
  )
}
