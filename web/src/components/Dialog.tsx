import { useEffect, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'

export function Dialog({ title, close, children, drawer = false }: {
  title: string, close: () => void, children: ReactNode, drawer?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = ref.current!
    element.showModal()
    return () => element.close()
  }, [])
  return (
    <dialog ref={ref} className={'panel' + (drawer ? ' side' : '')} onCancel={close}
      onClick={e => { if (e.target === e.currentTarget) close() }} aria-label={title}>
      <div className="panel-inner">
        <div className="panel-head">
          <h2>{title}</h2>
          <button className="square" onClick={close} aria-label="Close"><X size={19}/></button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
