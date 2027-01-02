export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type UserRole = "operator" | "approver" | "admin";
export type Platform = "eos" | "ios" | "iosxe";
export type TargetPlatform = Platform | "any";
export type ConnectionMode = "simulated" | "real";
export type Transport = "simulated" | "ssh_netmiko" | "eapi" | "napalm";
export type DeviceStatus =
  "in_sync" | "out_of_sync" | "unreachable" | "unassigned";
export type TaskStatus =
  | "pending"
  | "in_change_control"
  | "approved"
  | "running"
  | "waiting"
  | "completed"
  | "failed"
  | "cancelled"
  | "superseded";
export type TaskKind = "configuration" | "os_upgrade" | "custom";
export type TaskStepKind = "action" | "wait";
export type TaskStepStatus =
  | "pending"
  | "running"
  | "waiting"
  | "completed"
  | "failed"
  | "cancelled"
  | "skipped";
export type TaskStepWaitCondition = "time" | "device_reachable";
export type ChangeControlStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "rejected"
  | "executing"
  | "completed"
  | "completed_with_errors"
  | "cancelled";

export type ChangeControlExecutionMode = "sequential" | "parallel";

export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  roles: UserRole[];
  role_display: string;
  can_edit_config: boolean;
  can_approve_cc: boolean;
  is_admin: boolean;
  is_active: boolean;
  date_joined: string;
}

export interface Role {
  id: number;
  name: UserRole;
  name_display: string;
}

export interface UserFormPayload {
  username?: string;
  email?: string;
  first_name?: string;
  last_name?: string;
  password?: string;
  roles?: UserRole[];
  is_active?: boolean;
}

export interface AuthResponse {
  access: string;
  refresh: string;
  user: User;
}

export interface ConfigurationRevision {
  id: number;
  device: number;
  version: number;
  content: string;
  comment: string;
  author_username: string;
  created_at: string;
  is_intended: boolean;
}

export interface ConfigurationRevisionDiffResponse {
  device_id: number;
  revision: ConfigurationRevision;
  compare: string;
  from_label: string;
  to_label: string;
  diff_unified: string;
  diff_stats: DiffStats;
  diff_rows: DiffRow[];
}

export interface PromoteRevisionResponse {
  device: Device;
  created_task_ids: number[];
  created_tasks: TaskDetail[];
}

export interface Device {
  id: number;
  hostname: string;
  management_ip: string;
  platform: Platform;
  platform_display: string;
  vendor: string;
  model: string;
  os_version: string;
  site: string;
  connection_mode: ConnectionMode;
  connection_mode_display: string;
  transport: Transport;
  transport_display: string;
  ssh_port: number;
  api_port: number;
  username: string;
  password?: string;
  enable_secret?: string;
  has_credentials: boolean;
  verify_ssl: boolean;
  intended_revision: number | null;
  intended_version: number | null;
  intended_content: string;
  revision_count: number;
  running_config: string;
  intended_config: string;
  status: DeviceStatus;
  status_display: string;
  pending_tasks_count: number;
  last_sync_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DiffStats {
  added: number;
  removed: number;
  has_changes: boolean;
  total_previous_lines?: number;
  total_proposed_lines?: number;
}

export interface DiffRow {
  type: "equal" | "insert" | "delete" | "replace";
  left_num: number | null;
  left_text: string;
  right_num: number | null;
  right_text: string;
}

export interface DeviceDiffResponse {
  device_id: number;
  hostname: string;
  intended_version: number | null;
  diff_unified: string;
  diff_stats: DiffStats;
  diff_rows: DiffRow[];
}

export interface TaskSummary {
  id: number;
  device: number;
  device_hostname: string;
  device_platform: Platform;
  device_platform_display: string;
  device_connection_mode: ConnectionMode;
  revision: number | null;
  revision_version: number | null;
  action:
    | "apply_configlet"
    | "remove_configlet"
    | "rollback"
    | "os_upgrade"
    | "custom";
  action_display: string;
  kind: TaskKind;
  kind_display: string;
  status: TaskStatus;
  status_display: string;
  description: string;
  diff_stats: DiffStats;
  change_control: number | null;
  change_control_title: string | null;
  change_control_position?: number | null;
  created_by_username: string;
  created_at: string;
  updated_at: string;
  executed_at: string | null;
}

export interface TaskStep {
  id: number;
  position: number;
  kind: TaskStepKind;
  kind_display: string;
  status: TaskStepStatus;
  status_display: string;
  handler: string;
  payload: Record<string, unknown>;
  wait_condition: TaskStepWaitCondition | "";
  wait_condition_display: string;
  wait_seconds: number | null;
  probe_interval_seconds: number;
  max_wait_seconds: number;
  max_attempts: number;
  attempts: number;
  resume_at: string | null;
  last_error: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskStepInput {
  kind: TaskStepKind;
  handler?: string;
  payload?: Record<string, unknown>;
  wait_condition?: TaskStepWaitCondition;
  wait_seconds?: number;
  probe_interval_seconds?: number;
  max_wait_seconds?: number;
  max_attempts?: number;
}

export interface CreateSteppedTaskPayload {
  device: number;
  kind: "custom" | "os_upgrade";
  description?: string;
  start?: boolean;
  steps: TaskStepInput[];
}

export interface CreateOsUpgradeTaskPayload {
  device: number;
  image_url: string;
  target_version: string;
  boot_variable: string;
  description?: string;
  start?: boolean;
  probe_interval_seconds: number;
  max_wait_seconds: number;
}

export interface TaskDetail extends TaskSummary {
  previous_config: string;
  proposed_config: string;
  diff_unified: string;
  diff_rows: DiffRow[];
  execution_log: string;
  error_message: string;
  steps: TaskStep[];
}

export interface ChangeControlEvent {
  id: number;
  event_type: string;
  message: string;
  actor_username: string;
  created_at: string;
}

export interface ChangeControlSummary {
  id: number;
  title: string;
  description: string;
  status: ChangeControlStatus;
  status_display: string;
  execution_mode: ChangeControlExecutionMode;
  execution_mode_display: string;
  task_count: number;
  devices_summary: string[];
  created_by: number | null;
  created_by_username: string;
  submitted_by_username: string;
  submitted_at: string | null;
  reviewed_by_username: string;
  reviewed_at: string | null;
  review_comment: string;
  executed_by_username: string;
  executed_at: string | null;
  celery_task_id?: string;
  created_at: string;
  updated_at: string;
}

export interface ChangeControlDetail extends ChangeControlSummary {
  tasks: TaskDetail[];
  events: ChangeControlEvent[];
  can_approve: boolean;
}

export interface DashboardStats {
  totals: {
    devices: number;
    pending_tasks: number;
    pending_approval_ccs: number;
    approved_ccs: number;
    out_of_sync_devices: number;
    in_sync_devices: number;
  };
  devices_by_platform: Record<string, number>;
  devices_by_status: Record<string, number>;
  tasks_by_status: Record<string, number>;
  cc_by_status: Record<string, number>;
  recent_tasks: TaskSummary[];
  recent_change_controls: ChangeControlSummary[];
}

export interface DriverTestResult {
  success: boolean;
  message: string;
  log: string;
  error?: string;
}

export type CeleryTaskState = "active" | "reserved" | "scheduled";

export interface CeleryWorker {
  name: string;
  status: "online" | "unknown";
  pool: string;
  concurrency: number | null;
  active_tasks: number;
  reserved_tasks: number;
  scheduled_tasks: number;
  uptime: number | null;
  pid: number | null;
}

export interface CeleryTask {
  id: string;
  name: string;
  worker: string;
  state: CeleryTaskState;
  eta: string | null;
  retries: number;
  queue: string | null;
}

export interface CeleryOverview {
  available: boolean;
  workers: CeleryWorker[];
  tasks: CeleryTask[];
  error: string | null;
  warnings: string[];
}

export type SearchType = "devices" | "tasks" | "changeControls";

export interface SearchResultItem {
  id: number;
  label: string;
  detail: string;
}

export interface SearchGroup {
  type: SearchType;
  total: number;
  results: SearchResultItem[];
}

export interface SearchResponse {
  query: string;
  page: number;
  page_size: number;
  total: number;
  groups: SearchGroup[];
}
