export type RootType = 'mobility' | 'visibility' | 'accessibility' | 'daily_routine'
export type AgentType = RootType | `${RootType}_side${1|2}`
export type Mode = 'live' | 'mock'
export type RunStatus = 'running' | 'completed' | 'partial' | 'cancelled' | 'failed' | 'interrupted'

export interface SimulationObservation {
  summary: string
  model?: string
  person_location?: string
  person_state?: string
  environment_state?: string
  successful_interactions?: string[]
  inferred_concerns?: string[]
  reduced_light_established?: boolean
  reliability?: 'reliable'|'partial'|'unreliable'
  checkpoint_safe?: boolean
  artifact_events?: {time:number,description:string}[]
  evidence: {time:number, text:string, difficulty?:'possible'|'observed'|'none', concern?:string, spatial_support?:string, confidence?:string}[]
  valid: boolean
  artifacts: string[]
  uncertainties: string[]
  decision: string
  next_action: string
  decision_reason: string
}

export interface SimulationNode {
  id: string
  parent_id: string | null
  action: string
  prompt: string
  observation?: SimulationObservation | null
  status: string
  duration?: number
  raw?: boolean
  lighting?: string
  review?: {model:string,interpretation:string,room_drift:string[]}
  frame_source?: string
  decision?: string
  video_url?: string
  frame_url?: string
  error?: string | null
}

export interface AgentState {
  parent_id?: RootType
  origin_id?: string
  reason?: string
  fork_time?: number
  id: AgentType
  objective: string
  status: string
  nodes: SimulationNode[]
  error?: string | null
}

export interface EvidenceRef {
  video_url?:string
  agent_id: AgentType
  node_id: string
  time: number
}

export interface FinalReport {
  summary: string
  baseline_id?: string
  comparison?: {goal:string, verdict:string, before?:EvidenceRef & {text:string}, after?:EvidenceRef & {text:string}}[]
  layout?: {url?:string, changes?:string[],error?:string,draft?:boolean,unconfirmed?:string[]}
  findings: {
    box?: number[]
    kind?: string
    why?: string
    title: string
    detail: string
    priority: string
    recommendation: string
    refs: EvidenceRef[]
  }[]
  successes: string[]
  uncertainties: string[]
  limitations: string[]
  conclusions: Partial<Record<AgentType,string>>
  model: string
}

export interface RunSummary {
  saved_demo?: boolean
  id: string
  mode: Mode
  status: RunStatus
  created_at: string
  profile: string
}

export interface SimulationRun extends RunSummary {
  attempts?:number
  usage?:unknown[]
  environment_url: string
  agents: AgentState[]
  report?: FinalReport | null
  error?: string | null
  seq: number
  scene?: {
    room_type?: string
    lighting?: string
    walking_routes?: string[]
    person_constraints?: string[]
    uncertainties?: string[]
  }
}

export interface SimulationEvent {
  seq: number
  type: string
  run: SimulationRun
}
