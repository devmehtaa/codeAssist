export type RuntimeProject = {
  id: string;
  name: string;
  description?: string | null;
  created_at: string;
  updated_at: string;
};

export type RuntimeAgent = {
  id: string;
  project_id: string;
  name: string;
  host_name?: string | null;
  version?: string | null;
  environment: string;
  status: string;
  containers_seen: number;
  last_seen_at?: string | null;
  connection_state: "connected" | "warning" | "disconnected";
};

export type RuntimeService = {
  id: string;
  project_id: string;
  name: string;
  environment: string;
  image?: string | null;
  container_name?: string | null;
  latest_status?: string | null;
  latest_health_status?: string | null;
  latest_restart_count?: number | null;
  latest_cpu_percent?: number | null;
  latest_memory_usage_bytes?: number | null;
  latest_memory_limit_bytes?: number | null;
  latest_agent_id?: string | null;
  latest_container_id?: string | null;
  last_seen_at?: string | null;
};

export type RuntimeLog = {
  id: number;
  message: string;
  level?: string | null;
  log_timestamp: string;
};

export type IndexedRepo = {
  id: string;
  url: string;
  created_at: string;
  updated_at: string;
  file_count: number;
  chunk_count: number;
};

export type ServiceRepoMapping = {
  id: number;
  project_id: string;
  service_id: string;
  repo_id: string;
  repo_url?: string | null;
  branch?: string | null;
  path_prefix?: string | null;
  created_at: string;
  updated_at: string;
};

export type RuntimeServiceDetail = {
  service: RuntimeService;
  recent_logs: RuntimeLog[];
  repo_mapping?: ServiceRepoMapping | null;
};

export type RuntimeIncident = {
  id: string;
  project_id: string;
  service_id?: string | null;
  severity: string;
  status: string;
  title: string;
  summary?: string | null;
  recommended_runtime_action?: string | null;
  root_cause_confidence?: number | null;
  latest_agent_id?: string | null;
  latest_container_id?: string | null;
  created_at: string;
  updated_at: string;
};

export type RemediationAction = {
  id: string;
  project_id: string;
  agent_id?: string | null;
  service_id?: string | null;
  action_type: "restart_container";
  status: "pending" | "running" | "succeeded" | "failed";
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type AutoCorrectionPolicy = {
  project_id: string;
  restart_unhealthy_container_enabled: boolean;
  min_confidence: number;
  max_runs_per_hour: number;
  allowed_services: string[];
  require_human_approval: boolean;
};
