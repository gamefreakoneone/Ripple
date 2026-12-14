import {useEffect} from 'react'
import {create} from 'zustand'
import type {Mode, SimulationEvent, SimulationRun} from './types/simulation'

export const api = '/api/runs'
const current = 'ripple.current'
const replayId = new URLSearchParams(location.search).get('replay')
const requestedReplay = replayId && /^[a-zA-Z0-9_-]+$/.test(replayId) ? replayId : undefined
const reportId=new URLSearchParams(location.search).get('report')
export const requestedReport=reportId && /^[a-zA-Z0-9_-]+$/.test(reportId) ? reportId : undefined
export const savedRun = requestedReplay || requestedReport || localStorage.getItem(current)
const pending = 'ripple.pending'

export async function request<T>(url:string, body?:object):Promise<T> {
  let response:Response
  try {
    response = await fetch(url, {
      ...(body && {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),
      signal: AbortSignal.timeout(30000)
    })
  } catch {
    throw new Error('Cannot reach Ripple. Check the backend and run history before retrying.')
  }
  if (!response.ok) {
    const {detail} = await response.json().catch(()=>({}))
    throw new Error(typeof detail === 'string' ? detail : 'Request failed ('+response.status+'). Check your inputs and try again.')
  }
  return response.json()
}

interface Session {
  run?:SimulationRun
  events?:SimulationEvent[]
  index:number
  playing:boolean
  seconds:number
  busy:boolean
  error:string
  activity:string
  reconnecting:boolean
}

const blank = {run:undefined,events:undefined,index:0,playing:false,seconds:75,busy:false,error:'',activity:'',reconnecting:false}
export const useSession = create<Session>(()=>({...blank,busy:!!savedRun}))
export const update = useSession.setState
const state = useSession.getState
export function reset() {
  localStorage.removeItem(current)
  update(blank)
}

function display(run:SimulationRun) {
  localStorage.setItem(current,run.id)
  update({...blank,run})
}

async function transact(work:()=>Promise<void>) {
  if (state().busy) return
  update({busy:true,error:''})
  try {
    await work()
  } catch (error) {
    update({error:error instanceof Error ? error.message : 'Unexpected response from Ripple.'})
  } finally {
    update({busy:false})
  }
}

export function openRun(id:string,replay=false) {
  return transact(async()=>{
    if (!replay) return display(await request<SimulationRun>(api+'/'+id))
    const events = await request<SimulationEvent[]>(api+'/'+id+'/replay')
    if (!events.length) throw new Error('No saved events for this run.')
    display(events[0].run)
    update({events,playing:true,activity:events[0].type})
  })
}

export function launch(mode:Mode,profile:string,image?:string, goals?:string[]) {
  return transact(async()=>{
    const url=goals ? api+'/'+state().run?.id+'/retest' : api
    const payload = goals ? {goals} : {mode,profile,image}
    if (mode==='live') {
      const backend=await request<{demo_version?:number}>('/api/providers')
      if (backend.demo_version!==3) throw new Error('Restart the Ripple backend before launching a new run. The running server is out of date.')
    }
    // Keep only a payload fingerprint and request identifier across uncertain POSTs.
    const bytes = new TextEncoder().encode(JSON.stringify([url,payload]))
    const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).join('-')
    const [hash,key] = sessionStorage.getItem(pending)?.split(':') ?? []
    const idempotency_key = hash === digest && key ? key : crypto.randomUUID()
    sessionStorage.setItem(pending,digest+':'+idempotency_key)
    display(await request<SimulationRun>(url,{...payload,idempotency_key}))
    sessionStorage.removeItem(pending)
  })
}

export function generateLayout(id:string) {
  return transact(async()=>{
    const run=await request<SimulationRun>(api+'/'+id+'/layout',{})
    if(state().run?.id===id) display(run)
  })
}

export function control(action:'cancel'|'resume') {
  const id = state().run?.id
  if (id && !state().events) return transact(async()=>{
    const run = await request<SimulationRun>(api+'/'+id+'/'+action,{})
    if (run.seq >= (state().run?.seq ?? 0)) display(run)
  })
}

export function seek(index:number) {
  const events = state().events
  if (!events || !events[index]) return
  const event = events[index]
  update({index,run:event.run,activity:event.type,playing:state().playing && index < events.length-1})
}

export function useConnection() {
  const {run,events,index,playing,seconds} = useSession()
  const active = run?.status === 'running' && !events ? run.id : undefined
  useEffect(()=>{
    if (savedRun) {
      update({busy:false})
      if (requestedReplay) history.replaceState(null,'',location.pathname)
      void openRun(savedRun,!!requestedReplay)
    }
  },[])
  useEffect(()=>{
    if (!events || !playing) return
    const timer = setTimeout(()=>seek(index+1), seconds*1000/events.length)
    return ()=>clearTimeout(timer)
  },[events,index,playing,seconds])
  useEffect(()=>{
    if (!active) return
    let done = false
    let ws:WebSocket
    let delay = 1000
    let timer:number
    function connect() {
      const url = new URL(api+'/'+active+'/ws',location.href)
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
      url.searchParams.set('after',String(state().run?.seq ?? 0))
      ws = new WebSocket(url)
      ws.onopen = ()=>{ if (!done) { delay=1000; update({reconnecting:false}) } }
      ws.onmessage = message=>{
        const event:SimulationEvent = JSON.parse(message.data)
        const now = state().run
        if (!done && now && now.id === active && event.seq > now.seq)
          update({run:event.run,activity:event.type})
      }
      ws.onclose = ()=>{
        if (done) return
        update({reconnecting:true})
        timer = window.setTimeout(async()=>{
          try {
            const latest = await request<SimulationRun>(api+'/'+active)
            if (!done && latest.seq >= (state().run?.seq ?? 0)) update({run:latest,reconnecting:false})
          } catch { /* Keep the last snapshot visible until reconnection. */ }
          if (!done && state().run?.status === 'running') connect()
        },delay)
        delay = Math.min(10000, delay*2)
      }
    }
    connect()
    return ()=>{ done=true; clearTimeout(timer); ws.close() }
  },[active])
}
