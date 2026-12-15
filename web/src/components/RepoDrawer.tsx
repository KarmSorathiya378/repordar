import { useEffect, useState } from 'react'
import { ArrowUpRight, BookOpen, Copy, Star, GitFork } from 'lucide-react'
import { apiRepoDetail, type RepoDetail, type RepoResult } from '@/lib/api'
import { Dialog } from './Dialog'

export function RepoDrawer({ repo, onClose, onTopicClick }: {
  repo: RepoResult, onClose: () => void, onTopicClick: (topic: string) => void
}) {
  const [detail, setDetail] = useState<RepoDetail | null>(null)
  const [error, setError] = useState(false)
  const [filter, setFilter] = useState('')
  const [message, setMessage] = useState('')
  const url = 'https://github.com/' + repo.full_name
  const clone = 'git clone ' + url + '.git'
  useEffect(() => {
    let ignore = false
    apiRepoDetail(repo.full_name).then(d => { if (!ignore) setDetail(d) })
      .catch(() => { if (!ignore) setError(true) })
    return () => { ignore = true }
  }, [repo.full_name])

  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text)
      setMessage(label + ' copied')
    } catch { setMessage('Select the text to copy it manually.') }
    setTimeout(() => setMessage(''), 2000)
  }

  const data = detail || repo
  const lines = detail?.readme?.split('\n').filter(line => line.toLowerCase().includes(filter.toLowerCase()))
  return (
    <Dialog title="Repository details" close={onClose} drawer>
      <h3>{repo.full_name}</h3>
      {data.problem && <><h3>Use case</h3><p>{data.problem}</p><h3>How it helps</h3></>}
      <p>{data.solution || data.description}</p>
      <div className="info-row">
        <span><Star size={15} className="star"/>{data.stars.toLocaleString()}</span>
        <span><GitFork size={15}/>{data.forks?.toLocaleString() || 0}</span>
        <span>{data.language}</span><span>{data.license || 'License unspecified'}</span>
      </div>
      <div className="tags">{data.topics.map(t => <button key={t} onClick={() => onTopicClick(t)}>{t}</button>)}</div>
      {data.pushed_at && <p>Last push {new Date(data.pushed_at).toLocaleDateString()}</p>}
      <a className="primary" href={url} target="_blank" rel="noreferrer">Open GitHub <ArrowUpRight size={16}/></a>
      <div className="clone"><code>{clone}</code><button className="square" aria-label="Copy clone command" onClick={() => copy(clone, 'Command')}><Copy size={16}/></button></div>
      {message && <p role="status">{message}</p>}
      <div className="panel-head"><h3><BookOpen size={18}/> README</h3>
        {detail?.readme && <button className="control" onClick={() => copy(detail.readme, 'README')}>Copy README</button>}</div>
      {detail?.readme ? <>
        <input className="control" aria-label="Find in README" placeholder="Find in README…" value={filter} onChange={e => setFilter(e.target.value)}/>
        <pre>{lines?.join('\n') || 'No matching lines'}</pre>
      </> : detail || error ? <p>{error && 'Details unavailable. '}<a className="link" href={url+'#readme'} target="_blank" rel="noreferrer">Read the documentation on GitHub ↗</a></p>
        : <p role="status">Loading README…</p>}
      {detail && <details><summary>Repository metadata</summary><pre>{JSON.stringify({ ...detail, readme: undefined }, null, 2)}</pre></details>}
    </Dialog>
  )
}
