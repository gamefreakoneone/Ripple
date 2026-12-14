import {useEffect, useRef, useState, type CSSProperties, type ReactNode} from 'react'
import {ReactFlow, Background, BaseEdge, Handle, Position, useReactFlow, useViewport, type Edge, type EdgeProps, type Node} from '@xyflow/react'
import {Image as Photo, Upload, Minus, Plus, Scan, Footprints, Moon, Hand, Phone, Maximize2, ChevronUp, ChevronDown, Video, Clock3, ShieldAlert} from 'lucide-react'
import type {AgentState, AgentType, EvidenceRef, SimulationNode, SimulationRun} from './types/simulation'
import scene from '../../assets/scenes/living-room-pan2.png'

const originals = {
  mobility: {label:'Mobility',color:'#84b6ff',Icon:Footprints},
  visibility: {label:'Visibility',color:'#c3a2ff',Icon:Moon},
  accessibility: {label:'Accessibility',color:'#66dbc2',Icon:Hand},
  daily_routine: {label:'Daily routine',color:'#ffc580',Icon:Phone},
}
export const branches = {...originals} as Record<AgentType,typeof originals.mobility>
for (const [key,branch] of Object.entries(originals)) {
  for (const n of [1,2]) branches[(key+'_side'+n) as AgentType]={...branch,label:branch.label+' · Path '+n}
}
export const clean = (s:string)=>s.replaceAll('_',' ').replaceAll('.',' ').toLowerCase()
export const stamp = (time:number)=>Math.floor(time/60)+':'+(time%60).toFixed(1).padStart(4,'0')
export const accent = (id:AgentType)=>({'--accent':branches[id].color} as CSSProperties)

function Card({data}:{data:Record<string,unknown>}) {
  return <>
    {!data.root && <Handle type="target" position={Position.Top}/>}
    {data.label as ReactNode}
    <Handle type="source" position={Position.Bottom}/>
  </>
}
const nodeTypes = {card:Card}
const width=326, pitch=360, step=406, firstY=425
// A rejected clip stays visible. Route around it to the actual prior checkpoint.
function RetryEdge({id,sourceX:x,sourceY:y,targetY:end,style}:EdgeProps) {
  const side=x+pitch/2
  const path=`M ${x} ${y} v 6 q 0 8 8 8 H ${side-8} q 8 0 8 8 V ${end-23} q 0 8 -8 8 H ${x+8} q -8 0 -8 8 V ${end}`
  return <BaseEdge id={id} path={path} style={{...style,strokeDasharray:'5 4'}}/>
}
const edgeTypes = {retry:RetryEdge}
const options = {padding:.12,maxZoom:1.25}
const animated = ()=>matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 440

interface Props {
  run?:SimulationRun
  image?:string
  replace:(file?:File)=>void
  inspect:(ref:EvidenceRef)=>void
  showAgent:(id:AgentType)=>void
  showSource:()=>void
}

function Clip({node,agent,index,inspect}:{node:SimulationNode,agent:AgentState,index:number,inspect:Props['inspect']}) {
  const obs = node.observation
  const open = (time=0)=>inspect({agent_id:agent.id,node_id:node.id,time})
  const [broken,setBroken] = useState(false)
  const player=useRef<HTMLVideoElement>(null)
  const [started,setStarted]=useState(false)
  const flag=obs?.evidence.find(e=>e.difficulty==='observed') ?? obs?.evidence.find(e=>e.difficulty==='possible')
  const level=obs && !obs.valid?'invalid':flag?.difficulty ?? ''
  return <section className={'clip '+level} style={accent(agent.id)}>
    <div className="row">
      <button className="grow title" onClick={()=>open()} title={node.action}>
        <span>{String(index+1).padStart(2,'0')}</span>
        <b>{node.action || 'Planning'}</b>
      </button>
      <button className="square" aria-label={'Inspect '+branches[agent.id].label+' step '+(index+1)} onClick={()=>open()}><Maximize2 size={16}/></button>
    </div>
    {node.video_url && !broken ?
      <div className="nodrag nopan relative">
        <video ref={player} src={node.video_url} poster={node.frame_url} playsInline muted preload="none"
          controls={started} onPlay={()=>setStarted(true)} onError={()=>setBroken(true)}/>
        {!started && <button aria-label={'Play '+branches[agent.id].label+' step '+(index+1)}
          className="inline-play" onClick={()=>void player.current?.play().catch(()=>setBroken(true))}>
          <span>▶</span>
        </button>}
      </div> :
      <div className="waiting"><Video size={26}/>{broken?'Video unavailable':clean(node.status)}</div>}
    <button className="description" onClick={()=>open(flag?.time)}>
      <div className="row">
        <span className="state">{flag ? (level==='observed'?'Difficulty observed':'Possible obstacle') : clean(node.decision || obs?.decision || node.status)}</span>
        {obs && <span className={obs.valid?'':'warning'}>{!obs.valid && <ShieldAlert size={14}/>}{obs.artifacts.length || obs.artifact_events?.length ? 'Simulation artifact' : obs.valid?'Usable clip':'Generation defect'}</span>}
      </div>
      <p>{node.error || flag?.concern || flag?.text || obs?.summary || node.action}</p>
    </button>
    <div className="row times">
      {(flag?[flag,...(obs?.evidence.filter(e=>e!==flag)??[])]:obs?.evidence)?.slice(0,2).map((e,i)=><button key={i} title={e.text} onClick={()=>open(e.time)}><Clock3 size={13}/>{stamp(e.time)}</button>)}
      <button className="ml-auto" onClick={()=>open()}>Inspect</button>
    </div>
  </section>
}

export function Graph({run,image,replace,inspect,showAgent,showSource}:Props) {
  const {zoomIn,zoomOut,fitView,fitBounds,setCenter} = useReactFlow()
  const {zoom}=useViewport()
  const [hidden,setHidden]=useState<Set<AgentType>>(new Set())
  const [active,setActive]=useState<AgentType>()
  const id=run?.id
  const primaryCount=run?.agents.filter(a=>!a.parent_id).length || 4
  function offset(agent:AgentState){
    const parent=run?.agents.find(a=>a.id===agent.parent_id)
    return parent ? firstY+step*(1+parent.nodes.findIndex(n=>n.id===agent.origin_id))-260 : 0
  }
  const branchesReady=!!run?.agents.length
  const [notice,setNotice]=useState<AgentState>()
  const newest=run?.agents.at(-1)
  useEffect(()=>{
    if(!newest?.parent_id || run?.status!=='running') { setNotice(undefined);return }
    setNotice(newest)
    const timer=window.setTimeout(()=>setNotice(undefined),9000)
    return ()=>clearTimeout(timer)
  },[id,newest?.id,run?.status])
  useEffect(()=>{
    let timer=0
    function resize() {
      clearTimeout(timer)
      timer=window.setTimeout(()=>{
        if (!id) void fitView(options)
        else void fitBounds({x:0,y:0,width:pitch*(primaryCount-1)+width,height:firstY+540},{padding:.08})
      },120)
    }
    window.addEventListener('resize',resize)
    return ()=>{clearTimeout(timer);window.removeEventListener('resize',resize)}
  },[id,fitView,fitBounds,primaryCount])
  useEffect(()=>{
    setHidden(new Set())
    setActive(undefined)
    const raf = window.setTimeout(()=>{
      const duration=animated()
      if (!id) void fitView({...options,duration})
      else void fitBounds({x:0,y:0,width:pitch*(primaryCount-1)+width,height:firstY+540},{padding:.08,duration})
    },80)
    return ()=>clearTimeout(raf)
  },[id,branchesReady,fitBounds,fitView])
  const toggle = (id:AgentType)=>{
    const next=new Set(hidden)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setHidden(next)
  }
  const root = <section className={run?'source compact':'source'}>
    <div className="row">
      <Photo size={19} color="#80adff"/> Starting environment
      {run ? <button className="ml-auto square" onClick={showSource} aria-label="View environment and profile"><Maximize2 size={16}/></button> :
        <label className="nodrag nopan ml-auto"><Upload size={16}/> Replace image
          <input className="sr-only" type="file" accept="image/jpeg,image/png,image/webp"
            onChange={e=>{replace(e.target.files?.[0]); e.target.value=''}}/>
        </label>}
    </div>
    <img src={run?.environment_url || image || scene} alt="Starting environment" draggable={false} onClick={run?showSource:undefined}/>
  </section>
  const nodes:Node[] = [{id:'source',type:'card',position:{x:run?pitch*(primaryCount-1)/2:0,y:0},data:{label:root,root:true},style:run?{width,height:222}:{width:900,height:556}}]
  const edges:Edge[]=[]
  function link(source:string,target:string,color:string,animated:boolean,retry=false) {
    edges.push({id:source+'-'+target,source,target,animated,type:retry?'retry':'default',style:{stroke:color,strokeWidth:2,opacity:.72}})
  }
  function focus(agent:AgentState,column:number) {
    setActive(agent.id)
    if (hidden.has(agent.id)) toggle(agent.id)
    const last = agent.nodes.length-1
    const y = offset(agent)+(last < 0 ? 320 : firstY+step*last+180)
    void setCenter(column*pitch+width/2,y,{zoom:Math.min(1.25,(innerWidth-32)/width,(innerHeight-190)/370),duration:animated()})
  }
  run?.agents.forEach((agent,column)=>{
    const {id,status}=agent
    const {label,color,Icon}=branches[id]
    const x=column*pitch
    const busy=run.status==='running' && ['pending','planning','generating','observing','continuing'].includes(status)
    const heading=<section className={'agent'+(busy?' busy':'')} style={accent(id)}>
      <div className="row">
        <button onClick={()=>showAgent(id)}><Icon size={20}/>{label}</button>
        <button className="square ml-auto" disabled={!agent.nodes.length} onClick={()=>toggle(id)}
          aria-label={(hidden.has(id)?'Expand ':'Collapse ')+label} aria-expanded={!hidden.has(id)}>
          {agent.nodes.length}{hidden.has(id)?<ChevronDown size={16}/>:<ChevronUp size={16}/>}
        </button>
      </div>
      <button className="objective" onClick={()=>showAgent(id)}>
        <p title={agent.objective}>{agent.objective || 'Waiting for scene analysis'}</p>
        <span className={'state '+(agent.error?'warning':'')} title={agent.error || undefined}><i/>{clean(agent.error || status)}</span>
      </button>
    </section>
    nodes.push({id,type:'card',position:{x,y:260+offset(agent)},data:{label:heading},style:{width,height:132}})
    const origin=agent.parent_id ? hidden.has(agent.parent_id) ? agent.parent_id : agent.parent_id+'-'+agent.origin_id : 'source'
    link(origin,id,color,busy)
    if (!hidden.has(id)) agent.nodes.forEach((node,index)=>{
      const key=id+'-'+node.id
      nodes.push({id:key,type:'card',position:{x,y:firstY+step*index+offset(agent)},style:{width,height:366},
        data:{label:<Clip agent={agent} node={node} index={index} inspect={inspect}/>}})
      const parent=node.parent_id && (!agent.parent_id || node.parent_id.startsWith(id+"-")) ? id+'-'+node.parent_id : id
      const retry=index>0 && node.parent_id!==agent.nodes[index-1].id
      link(parent,key,color,busy && index===agent.nodes.length-1,retry)
    })
  })
  return <>
    <main className={run?'investigation':''}>
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} nodesDraggable={false}
        nodesConnectable={false} elementsSelectable={false} fitView fitViewOptions={options}
        minZoom={.055} maxZoom={3} noPanClassName="nopan">
        <Background gap={22} size={1.1} color="#30333a"/>
      </ReactFlow>
    </main>
    <nav>
      <button aria-label="Zoom out" onClick={()=>zoomOut()}><Minus/></button>
      {Math.round(zoom*100)}%
      <button aria-label="Zoom in" onClick={()=>zoomIn()}><Plus/></button>
      <button aria-label="Fit scene" onClick={()=>{ setActive(undefined); void fitView({...options,duration:animated()}) }}><Scan/></button>
    </nav>
    {notice && <button className="forkNotice" onClick={()=>{showAgent(notice.id);setNotice(undefined)}} aria-live="polite">
        <b>New investigation · {notice.objective}</b><span>{notice.reason}</span>
      </button>}
    {!!run?.agents.length && <div className="shortcuts">
      {run.agents.map((agent,col)=>{
        const {Icon,label}=branches[agent.id]
        return <button key={agent.id} style={accent(agent.id)} title={'Focus '+label} aria-label={'Focus '+label}
          className={active===agent.id?'selected':''} onClick={()=>focus(agent,col)}>
          <Icon size={16}/><span>{label}</span>{agent.nodes.length}
        </button>
      })}
    </div>}
  </>
}
