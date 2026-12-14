import {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ReactFlowProvider} from '@xyflow/react'
import {UserRound,Play,History as Clock,RotateCcw,Square,Pause,Plus,FileText,X} from 'lucide-react'
import {branches,Graph,clean} from './Graph'
import {AgentPanel,Dialog,History,Inspector,Report,Source,type Panel} from './Panels'
import {requestedReport,useSession,useConnection,launch,update,reset,control,openRun,seek} from './session'
import type {EvidenceRef,Mode} from './types/simulation'
import '@xyflow/react/dist/style.css'
import './style.css'

const person='My 78-year-old Indian grandfather recently had knee replacement surgery. He uses two aluminium underarm crutches and has difficulty walking and turning.'

function Replay() {
  const {index,events,playing,seconds}=useSession()
  if (!events) return null
  const last=events.length-1
  return <div className="timeline">
    <button className="square" aria-label={playing?'Pause replay':'Play replay'} onClick={()=>{
      if (last===index) seek(0)
      update({playing:!playing})
    }}>{playing?<Pause size={16}/>:<Play size={16}/>}</button>
    <input type="range" min={0} max={last} value={index} aria-label="Replay event"
      onChange={e=>{update({playing:false}); seek(Number(e.target.value))}}/>
    <span>{index+1} / {events.length}</span>
    <select aria-label="Replay duration" value={seconds} onChange={e=>update({seconds:Number(e.target.value)})}>
      <option value={75}>75 sec</option><option value={30}>30 sec</option><option value={10}>10 sec</option>
    </select>
  </div>
}

function Workspace() {
  const [online,setOnline]=useState(false)
  const [profile,setProfile]=useState(person)
  const [image,setImage]=useState<string>()
  const [reading,setReading]=useState(false)
  const [mode,setMode]=useState<Mode>('live')
  const [panel,setPanel]=useState<Panel>()
  const [selected,setSelected]=useState<EvidenceRef>()
  const {run,busy,error,events,reconnecting,activity}=useSession()
  useConnection()
  useEffect(()=>{
    setPanel(run && run.id===requestedReport && run.report?'report':undefined)
    setSelected(undefined)
  },[run?.id])
  useEffect(()=>{
    const ping=async()=>{
      try {
        const res=await fetch('/health',{signal:AbortSignal.timeout(4000)})
        setOnline(res.ok && (await res.json()).status==='ok')
      } catch {setOnline(false)}
    }
    void ping()
    const timer=setInterval(ping,10000)
    return ()=>clearInterval(timer)
  },[])

  async function replace(file?:File) {
    if (!file || reading) return
    setReading(true)
    try {
      if (!['image/png','image/jpeg','image/webp'].includes(file.type) || file.size>16*1024*1024) throw Error()
      const photo=new Image()
      const data=await new Promise<string>((resolve,reject)=>{
        const reader=new FileReader()
        reader.onload=()=>resolve(String(reader.result))
        reader.onerror=reject
        reader.readAsDataURL(file)
      })
      photo.src=data
      await photo.decode()
      if (photo.naturalWidth*photo.naturalHeight>32_000_000) throw Error()
      setImage(data)
      update({error:''})
    } catch {
      update({error:'Choose a valid PNG, JPEG or WebP up to 16 MiB and 32 megapixels.'})
    } finally {setReading(false)}
  }
  function close() {setPanel(undefined);setSelected(undefined)}
  function show(view:Panel) {
    update({playing:false,error:''})
    setPanel(view)
  }
  function inspect(ref:EvidenceRef) {
    update({playing:false})
    setSelected(ref)
  }
  const focus=run?.agents.find(a=>a.id===(selected?.agent_id || panel))
  const step=focus?.nodes.findIndex(n=>n.id===selected?.node_id) ?? -1
  const ongoing=run?.status==='running' && !events
  const replay=!!events
  const status=reconnecting?'Reconnecting…':run?.error || (activity && (ongoing || replay) ? activity : run?.status)
  return <>
    <header className="row">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" stroke="#679fff" strokeWidth="2.5">
        {[4,10,16].map(r=><ellipse key={r} cx="18" cy="18" rx={r} ry={r*.66} transform="rotate(-32 18 18)"/>)}
      </svg>
      <strong>Ripple</strong>
      {!run && <span className="workspace-label">Simulation workspace</span>}
      {run && <div className="mode">{replay?'Replay · ':''}{run.mode}</div>}
      {status && <span className={'activity state '+(run?.error?'warning':'')} aria-live="polite" title={status}>{clean(status)}</span>}
      <div className="grow"/>
      <small title={'Backend '+(online?'connected':'offline')}><i className={online?'online':''}/><span>Backend {online?'connected':'offline'}</span></small>
      <button className="secondary" aria-label="Run history" onClick={()=>show('history')} disabled={busy}><Clock size={16}/><span>History</span></button>
      {run && !ongoing && <button className="secondary" aria-label="Reset workspace" disabled={busy} onClick={()=>{
        reset();setProfile(person);setImage(undefined);setMode(run.mode)
      }}><Plus size={16}/><span>New run</span></button>}
      {run && !ongoing && !replay && <button className="secondary" aria-label="Replay" disabled={busy} onClick={()=>openRun(run.id,true)}><RotateCcw size={16}/><span>Replay</span></button>}
      {run && !ongoing && !replay && !run.saved_demo && run.status!=='completed' && <button className="secondary" disabled={busy} onClick={()=>control('resume')}>Resume</button>}
      {ongoing && <button className="secondary stop" disabled={busy} onClick={()=>control('cancel')}><Square size={12} fill="currentColor"/>Stop</button>}
      {run?.report && (!events || run.seq===events.at(-1)?.seq) && <button className="primary" aria-label="View report" onClick={()=>show('report')}><FileText size={16}/><span>Report</span></button>}
    </header>
    <Graph run={run} image={image} replace={replace} inspect={inspect} showAgent={show} showSource={()=>show('source')}/>
    {!run && <aside>
      <div className="row profile-heading">
        <UserRound size={17} color="#80adff"/>
        <label htmlFor="profile">Who is this simulation for?</label>
        <button type="button" disabled={busy} onClick={()=>{
          setProfile(profile.trim() ? '' : person)
          document.getElementById('profile')?.focus()
        }}>{profile.trim()?'Clear':'Use example'}</button>
      </div>
      <textarea id="profile" rows={4} disabled={busy} maxLength={2000} required
        placeholder="Describe their age, how they move, any mobility aids they use and what they find difficult."
        value={profile} onChange={e=>setProfile(e.target.value)}/>
      <div className="launcher">
        <select aria-label="Simulation mode" disabled={busy} value={mode} onChange={e=>setMode(e.target.value as Mode)}>
          <option value="live">Live</option>
          <option value="mock">Mock · local fixtures</option>
        </select>
        <button className="primary" disabled={busy || reading || !profile.trim() || !online}
          onClick={()=>launch(mode,profile.trim(),image)}><Play size={15} fill="currentColor"/>{busy?'Opening…':'Run Simulation'}</button>
      </div>
    </aside>}
    {error && !panel && <div role="alert">{error}<button aria-label="Dismiss" onClick={()=>update({error:''})}><X size={16}/></button></div>}
    <Replay/>
    {panel && !selected && (panel!=='report' || run?.report) && <Dialog title={panel==='history'?'Run history':panel==='report'?'Investigation report':panel==='source'?'Starting environment':branches[panel].label} close={close}>
      {panel==='history' ? <History close={close}/> : run && (panel==='report' ? <Report run={run} inspect={inspect}/> :
        panel==='source' ? <Source run={run}/> : focus && <AgentPanel agent={focus} inspect={inspect}/>)}
    </Dialog>}
    {selected && run && focus && step>=0 && <Dialog title={branches[focus.id].label+' · Step '+(step+1)+(run.mode==='mock'?' · Mock':'')}
      close={close} back={panel?()=>setSelected(undefined):undefined}>
      <Inspector run={run} selected={selected}/>
    </Dialog>}
  </>
}

createRoot(document.getElementById('root')!).render(<ReactFlowProvider><Workspace/></ReactFlowProvider>)
