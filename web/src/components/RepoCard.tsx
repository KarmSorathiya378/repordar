import { useState } from 'react'
import { ArrowUpRight, Bookmark, GitFork, Star, Terminal, Check } from 'lucide-react'
import type { RepoResult } from '@/lib/api'

const colors: Record<string,string> = {
  Go: '#00add8', JavaScript: '#f1e05a', TypeScript: '#559cf0', Python: '#5892ca', Rust: '#dea584',
  Java: '#de8350', 'C++': '#ef6798', HTML: '#e34c26', Ruby: '#ef4946', Dart: '#01b4ab', Swift: '#f87244',
  C: '#9696a5', 'C#': '#75c858', Kotlin: '#ab75f6', CSS: '#ad80f8', Shell: '#89e051',
}
const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 })
export function RepoCard({ repo, saved, toggle, inspect, topic, rank }: {
  repo: RepoResult, saved: boolean, toggle: () => void, inspect: () => void,
  topic: (value: string) => void, rank?: number
}) {
  const [owner, name] = repo.full_name.split('/')
  const [missing, setMissing] = useState(false)
  const [copy, setCopy] = useState('')
  const url = 'https://github.com/' + repo.full_name
  const tags = repo.topics?.length ? repo.topics : (repo.field ? [repo.field] : [])
  const copyClone = async () => {
    try {
      await navigator.clipboard.writeText('git clone ' + url + '.git')
      setCopy('Copied')
    } catch { setCopy('Copy unavailable') }
    setTimeout(() => setCopy(''), 1800)
  }
  return (
    <article className="repo">
      <div className="repo-heading">
        {rank && <span className="rank">#{rank}</span>}
        <button className="identity" onClick={inspect} aria-label={'Inspect ' + repo.full_name}>
          <span className="avatar">
            {owner[0].toUpperCase()}
            {!missing && <img loading="lazy" alt="" referrerPolicy="no-referrer"
              onLoad={e => e.currentTarget.classList.add('loaded')}
              src={'https://avatars.githubusercontent.com/' + encodeURIComponent(owner) + '?s=96'}
              onError={() => setMissing(true)} />}
          </span>
          <span className="names"><strong>{name}</strong><span>{owner}</span></span>
        </button>
        <button className="save square" aria-label={(saved ? 'Unsave ' : 'Save ') + repo.full_name}
          aria-pressed={saved} onClick={toggle}><Bookmark size={19} fill={saved ? 'currentColor' : 'none'}/></button>
      </div>
      {repo.problem && <button className="task" onClick={inspect}>{repo.problem}</button>}
      <p className="description">{(repo.solution || repo.description || repo.snippet || 'Read the project overview on GitHub.')
        .replace(/^(?:\p{Extended_Pictographic}\uFE0F?\s*)+/u, '')}</p>
      <div className="tags">{tags.slice(0, 3).map(t =>
        <button key={t} onClick={() => topic(t)} title={'Search ' + t}>{t}</button>)}</div>
      {repo.snippet && <details className="proof">
        <summary>Why this matched</summary>
        <p>{repo.snippet.split('**').map((part, i) => i%2 ? <mark key={i}>{part}</mark> : part)}</p>
        <small>{[repo.bm25_score != null && 'Keyword match', repo.sem_score != null && 'Semantic similarity ' + repo.sem_score.toFixed(2)].filter(Boolean).join(' · ')}</small>
      </details>}
      <div className="repo-foot">
        <span title={repo.stars.toLocaleString() + ' stars'}><Star size={15} className="star"/>{compact.format(repo.stars)}</span>
        <span title="Forks"><GitFork size={14}/>{compact.format(repo.forks ?? 0)}</span>
        {repo.language && <span className="language"><i style={{ background: colors[repo.language] || '#a899d5' }}/>{repo.language}</span>}
        <button className="square" title="Copy clone command" aria-label={'Copy clone command for ' + name} onClick={copyClone}>
          {copy === 'Copied' ? <Check size={16}/> : <Terminal size={16}/>}
        </button>
        <a href={url} target="_blank" rel="noreferrer" className="square" title="Open on GitHub" aria-label={'Open ' + name + ' on GitHub'}><ArrowUpRight size={18}/></a>
        {copy && <span role="status" className="copy-status">{copy}</span>}
      </div>
    </article>
  )
}
