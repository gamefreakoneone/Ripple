import {useEffect, useRef, useState, type ReactNode} from 'react'
import {ArrowLeft, Clock3, Download, Film, Printer, RotateCcw, X} from 'lucide-react'
import {accent,branches,clean,stamp} from './Graph'
import {api,generateLayout,launch,openRun,request,useSession} from './session'
import type {AgentState,EvidenceRef,RunSummary,SimulationRun} from './types/simulation'

export type Panel = 'history'|'report'|'source'|AgentState['id']
type Props={run:SimulationRun,inspect:(ref:EvidenceRef)=>void}

export function Dialog({title,children,back,close}:{title:string,children:ReactNode,back?:()=>void,close:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const el=dialog.current!
    el.showModal()
    return ()=>el.close()
  },[])
  return <dialog ref={dialog} aria-label={title} onCancel={e=>{e.preventDefault(); (back || close)()}}
    onClick={e=>{ if (e.target === dialog.current) close() }}>
    <article>
      <div className="row bar">
        {back && <button className="square" aria-label="Back" onClick={back}><ArrowLeft size={19}/></button>}
        <h2>{title}</h2>
        <button className="ml-auto square" aria-label="Close" onClick={close}><X size={19}/></button>
      </div>
      {children}
    </article>
  </dialog>
}

export function History({close}:{close:()=>void}) {
  const [runs,setRuns]=useState<RunSummary[]>()
  const [failed,setFailed]=useState(false)
  const {busy,error}=useSession()
  useEffect(()=>{void request<RunSummary[]>(api).then(setRuns).catch(()=>setFailed(true))},[])
  async function load(id:string,replay=false) {
    await openRun(id,replay)
    if (!useSession.getState().error) close()
  }
  return <>
    {(failed || error) && <p className="warning">{error || 'Could not load run history.'}</p>}
    {!runs && !failed && <p>Loading runs…</p>}
    {runs?.length===0 && <p>No saved investigations yet.</p>}
    {runs?.map(run=><div className="history" key={run.id}>
      <div className="grow">
        <b>{run.saved_demo?'Saved demo · ':''}{run.mode.toUpperCase()} · {run.status}</b>
        <p>{new Date(run.created_at).toLocaleString()} · {run.id.slice(0,8)}</p>
        <div className="truncate" title={run.profile}>{run.profile}</div>
      </div>
      <button className="secondary" disabled={busy} onClick={()=>load(run.id)}>Open</button>
      {run.status!=='running' && <button className="secondary" disabled={busy} onClick={()=>load(run.id,true)}><RotateCcw size={14}/>Replay</button>}
    </div>)}
  </>
}

export function Source({run}:{run:SimulationRun}) {
  return <><img src={run.environment_url} alt="Saved starting environment"/>
    <h3>Person description</h3><p>{run.profile}</p>
    {run.scene?.room_type && <>
      <h3>Room overview</h3>
      <p>{run.scene.room_type} · {run.scene.lighting}</p>
      <List title="Possible walking routes" items={run.scene.walking_routes ?? []}/>
      <List title="Person-specific constraints" items={run.scene.person_constraints ?? []}/>
      <List title="Uncertainties" items={run.scene.uncertainties ?? []}/>
    </>}</>
}

export function AgentPanel({agent,inspect}:{agent:AgentState,inspect:Props['inspect']}) {
  return <div style={accent(agent.id)}>
    <p className="state">{clean(agent.status)}</p>
    {agent.error && <p className="warning">{clean(agent.error)}</p>}
    <p>{agent.objective || 'Waiting for scene analysis'}</p>
    {agent.parent_id && agent.origin_id && <><h3>Why this path opened</h3><p>{agent.reason}</p>
      <button className="secondary" onClick={()=>inspect({agent_id:agent.parent_id!,node_id:agent.origin_id!,time:agent.fork_time!})}>
        View starting observation · {stamp(agent.fork_time!)}</button></>}
    {agent.nodes.map((node,i)=><button key={node.id} className="step"
      onClick={()=>inspect({agent_id:agent.id,node_id:node.id,time:0})}>
      <Film size={18}/><div><b>Step {i+1} · {clean(node.status)}</b><p>{node.action}</p></div>
    </button>)}
  </div>
}

function List({title,items}:{title:string,items:string[]}) {
  return items.length ? <><h3>{title}</h3><ul>{items.map((item,i)=><li key={i}>{item}</li>)}</ul></> : null
}

export function Inspector({run,selected}:{run:SimulationRun,selected:EvidenceRef}) {
  const agent=run.agents.find(a=>a.id===selected.agent_id)!
  const node=agent.nodes.find(n=>n.id===selected.node_id)!
  const obs=node.observation
  const video=useRef<HTMLVideoElement>(null)
  const [broken,setBroken]=useState(false)
  const [time,setTime]=useState(selected.time)
  function play(t:number) {
    setTime(t)
    const el=video.current
    if (el) {
      if (el.readyState>=1) el.currentTime=Math.min(t,Math.max(0,el.duration-.04))
      void el.play().catch(()=>{})
    }
  }
  return <div style={accent(agent.id)}>
    {node.video_url && !broken && <video ref={video} playsInline muted controls src={node.video_url}
      onLoadedMetadata={()=>play(time)} onError={()=>setBroken(true)}/>}
    {broken && <p className="warning">The saved video is unavailable.</p>}
    {node.error && <p className="warning">{clean(node.error)}</p>}
    <h3>{node.action}</h3><p>{agent.objective}</p>
    {obs && <>
      <h3>{obs.valid?'Visual observation':'Generation defect · excluded from findings'}</h3>
      <p>{obs.summary}</p>
      {obs.reliability && <p>Footage · {obs.reliability} {obs.checkpoint_safe===false && ' · Final frame excluded from continuation'}</p>}
      {obs.artifact_events?.map((e,i)=><button key={i} className="evidence" onClick={()=>play(e.time)}>
        <span>{stamp(e.time)}</span> Simulation artifact · {e.description}</button>)}
      {node.review && <><h3>Detailed review · {node.review.model}</h3>
        <p>{node.review.interpretation}</p>
        <List title="Room changes" items={node.review.room_drift}/></>}
      {obs.evidence.map((e,i)=><button key={i} className="evidence" disabled={!node.video_url || broken} onClick={()=>play(e.time)}>
        <span><Clock3 size={15}/>{stamp(e.time)}</span><div>{e.text}{e.concern && <p>{e.concern} · {e.confidence} confidence</p>}
          {e.spatial_support && <p>{e.spatial_support}</p>}</div>
      </button>)}
      <h3 className="state">{clean(node.decision || obs.decision)}</h3>
      <p>{obs.decision_reason}</p>
      {obs.next_action && ['CONTINUE','INVESTIGATE_ALTERNATIVE'].includes(node.decision || obs.decision) && <p>{obs.next_action}</p>}
      {obs.valid && <>
        <List title="Successful interactions" items={obs.successful_interactions ?? []}/>
        <List title="Inferred concerns to verify" items={obs.inferred_concerns ?? []}/>
      </>}
      <List title="Generation artifacts" items={obs.artifacts}/>
      <List title="Uncertainties" items={obs.uncertainties}/>
      {obs.model && <details><summary>Observed end state · {obs.model}</summary>
        <p>{obs.person_location}</p><p>{obs.person_state}</p><p>{obs.environment_state}</p>
        {(agent.parent_id??agent.id)==='visibility' && <p>Reduced light {obs.reduced_light_established?'established':'unconfirmed'}.</p>}
      </details>}
    </>}
    <details><summary>Generation prompt and continuity</summary>
      <p>{node.raw?'Raw prompt':'Requested prompt'} · {node.prompt}</p>
      {node.lighting && <p>{node.lighting}</p>}
      <p>From {node.parent_id && agent.parent_id && !node.parent_id.startsWith(agent.id+'-') ? 'parent checkpoint '+node.parent_id : node.parent_id ? 'step '+(agent.nodes.findIndex(n=>n.id===node.parent_id)+1) : 'the starting environment'}</p>
      {node.frame_url && <><h3>Final frame</h3><p>{node.frame_source}</p><img src={node.frame_url} alt="Final frame"/></>}
    </details>
  </div>
}

// Keep older reports readable without rewriting the archived evidence.
function reportCopy(text:string) {
  return text.replace(/^Exploratory (?:videos|simulations) /i,'Simulations ')
    .replace(/\bIn-person checks should focus on /g,'Focus on ')
    .replace(/Practical checks to evaluate in person include /g,'Check ')
    .replace(/^Evaluate in person /i,'Consider ')
    .replace(/ in person(?=\.)/gi,'')
}

function specificLimitation(text:string) {
  return !/^(?:These generated simulations are exploratory hypotheses|Exploratory generated videos cannot measure|Outputs are exploratory generated videos rather than physical trials)/i.test(text.trim())
}

export function Report({run,inspect}:Props) {
  const report=run.report!
  const {busy,error,events}=useSession()
  const [goals,setGoals]=useState<string[]>([])
  const layout=report.layout
  const roots=run.agents.filter(a=>!a.parent_id)
  return <div className="report">
    <div className="row exports">
      <a href={api+'/'+run.id+'/report'} download={'ripple-'+run.id+'.json'} className="secondary"><Download size={15}/> JSON</a>
      <button className="secondary" onClick={()=>window.print()}><Printer size={15}/> Print / Save PDF</button>
    </div>
    <p className="byline">{run.mode.toUpperCase()} · {new Date(run.created_at).toLocaleString()} · {report.model}</p>
    {layout?.url && <button className="secondary" onClick={()=>document.getElementById('proposal')?.scrollIntoView({block:'center'})}>View proposed room ↓</button>}
    <h3>What you can improve today</h3><p>{reportCopy(report.summary)}</p>
    {report.comparison && <><h3>Did the new layout help?</h3>
      {report.comparison.map((row,i)=><div className="finding" key={i}>
        <b>{row.goal}</b><p>{row.verdict}</p>
        <div className="pair">{[row.before,row.after].map((ev,j)=><div key={j}>
          <strong>{j?'Proposed':'Original'}</strong>
          {ev ? <><p>{ev.text}</p>
            {ev.video_url && <video controls playsInline muted preload="metadata" src={ev.video_url+'#t='+ev.time}/>} 
            <small>{stamp(ev.time)}</small></> : <p>No usable evidence</p>}</div>)}</div>
      </div>)}</>}
    <h3>Your room</h3>
    <div className="roomPhoto">
      <img src={run.environment_url} alt="Original room with numbered areas to check"/>
      {report.findings.map((f,i)=>{
        if(!f.box)return null
        const [t,l,b,r]=f.box
        return <button key={i} aria-label={f.title} title={f.title} className={'mark '+f.kind}
          onClick={()=>document.getElementById('finding'+i)?.scrollIntoView({block:'center'})}
          style={{left:l/10+'%',top:t/10+'%',width:(r-l)/10+'%',height:(b-t)/10+'%'}}><b>{i+1}</b></button>
      })}
    </div>
    <h3>What we noticed</h3>
    {!report.findings.length && <p>No supported findings.</p>}
    {report.findings.map((finding,i)=><div className="finding" id={'finding'+i} key={i}>
      <b>{i+1}. {finding.title}</b><span className="priority">{finding.priority}</span>
      {finding.kind && <p className={'tag '+finding.kind}>{finding.kind==='possible'?'Possible obstacle':finding.kind==='success'?'Successful interaction':'Difficulty observed'}</p>}
      <p>{finding.detail}</p>
      {finding.why && <p><b>Why this matters</b> · {finding.why}</p>}
      {finding.recommendation && <p><b>What you can do</b> · {reportCopy(finding.recommendation)}</p>}
      <div className="row refs">
        {finding.refs.map((ref,j)=>{
          const agent=run.agents.find(a=>a.id===ref.agent_id)
          const index=agent?.nodes.findIndex(n=>n.id===ref.node_id) ?? -1
          return agent && index>=0 && <button key={j} style={accent(agent.id)} onClick={()=>inspect(ref)}>
            <Clock3 size={14}/>{branches[agent.id].label} · Step {index+1} · {stamp(ref.time)}
          </button>
        })}
      </div>
    </div>)}
    {!layout?.url && !run.saved_demo && !report.baseline_id && !events && !!report.findings.length &&
      ['partial','completed'].includes(run.status) && <>
      <h3>Room redesign</h3>
      <p>Use this report to create a proposed layout without generating new videos.</p>
      <button className="primary" disabled={busy} onClick={()=>generateLayout(run.id)}>Generate proposed layout</button>
      {error && <p className="warning">{error}</p>}
    </>}
    {run.status==='running' && !layout && <p aria-live="polite">Preparing the proposed room layout…</p>}
    {layout && <><h3 id="proposal">Proposed layout</h3>
      {layout.url ? <>
        <div className="pair">
          <figure><img src={run.environment_url} alt="Original room"/><figcaption>Original</figcaption></figure>
          <figure><img src={layout.url} alt="Proposed room"/><figcaption>{run.mode==='mock'?'Mock preview':'Proposed'}</figcaption></figure>
        </div>
        {run.mode==='live' && <h3>What changed</h3>}
        <ul>{layout.changes?.map((change,i)=><li key={i}>{change}</li>)}</ul>
        <List title="Changes still unconfirmed" items={layout.unconfirmed??[]}/>
        {!layout.draft && !events && run.status!=='running' && <fieldset className="retest">
          <legend>Choose goals to test again</legend>
          {roots.map(a=><label key={a.id}><input type="checkbox" checked={goals.includes(a.id)}
            onChange={()=>setGoals(goals.includes(a.id)?goals.filter(g=>g!==a.id):[...goals,a.id])}/>{a.objective}</label>)}
          <button className="primary" disabled={busy || !goals.length}
            onClick={()=>launch(run.mode,run.profile,undefined,goals)}>Test improved room</button>
          {error && <p className="warning">{error}</p>}
        </fieldset>}
      </> : <p>The room preview is unavailable. {clean(layout.error??'')}</p>}</>}
    <List title="What went well" items={report.successes}/>
    <List title="What we couldn't confirm" items={[...report.uncertainties,...run.agents.filter(a=>a.status!=='completed').map(a=>a.objective)]}/>
    <details><summary>Investigation details</summary>
    {layout?.draft && <p>Retest unavailable due to additional layout changes.</p>}
    <p>{run.attempts??0} video attempts · {run.usage?.length??0} Gemini requests</p>
    {run.agents.map(agent=><div className="coverage" style={accent(agent.id)} key={agent.id}>
      <b>{branches[agent.id].label} · {clean(agent.status)}</b>
      <p>{agent.objective}</p><p>{agent.reason}</p>
      <p>{agent.nodes.filter(n=>n.observation?.valid).length} usable of {agent.nodes.length} steps</p>
      <p>{report.conclusions[agent.id]}</p>
      {agent.nodes.flatMap(n=>n.observation?.artifacts.map((a,i)=><p key={n.id+i}>{a}</p>)??[])}
    </div>)}
    <List title="Run notes" items={report.limitations.filter(specificLimitation)}/></details>
  </div>
}
