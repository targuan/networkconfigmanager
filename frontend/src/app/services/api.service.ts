import { Injectable, inject } from "@angular/core";
import { HttpClient, HttpParams } from "@angular/common/http";
import { Observable } from "rxjs";
import {
  ChangeControlDetail,
  ChangeControlExecutionMode,
  ChangeControlSummary,
  CeleryOverview,
  CreateOsUpgradeTaskPayload,
  CreateSteppedTaskPayload,
  DashboardStats,
  Device,
  DeviceDiffResponse,
  ConfigurationRevision,
  ConfigurationRevisionDiffResponse,
  DriverTestResult,
  PaginatedResponse,
  PromoteRevisionResponse,
  Role,
  SearchResponse,
  SearchType,
  TaskDetail,
  TaskSummary,
  User,
  UserFormPayload,
} from "../models/api.models";

@Injectable({ providedIn: "root" })
export class ApiService {
  private http = inject(HttpClient);

  private listParams(
    filters?: Record<string, string | number | undefined | null>,
  ): HttpParams {
    let params = new HttpParams();
    if (filters) {
      Object.entries(filters).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "")
          params = params.set(k, String(v));
      });
    }
    return params;
  }

  search(
    q: string,
    types?: SearchType[],
    page?: number,
    pageSize?: number,
  ): Observable<SearchResponse> {
    return this.http.get<SearchResponse>("/api/search/", {
      params: this.listParams({
        q,
        types: types?.join(","),
        page,
        page_size: pageSize,
      }),
    });
  }

  getDashboardStats(): Observable<DashboardStats> {
    return this.http.get<DashboardStats>("/api/dashboard/stats/");
  }

  getCeleryOverview(): Observable<CeleryOverview> {
    return this.http.get<CeleryOverview>("/api/celery/");
  }

  // Devices
  getDevices(
    filters?: Record<string, string | number>,
  ): Observable<PaginatedResponse<Device>> {
    return this.http.get<PaginatedResponse<Device>>("/api/devices/", {
      params: this.listParams(filters),
    });
  }

  getDevice(id: number): Observable<Device> {
    return this.http.get<Device>(`/api/devices/${id}/`);
  }

  createDevice(payload: Partial<Device>): Observable<Device> {
    return this.http.post<Device>("/api/devices/", payload);
  }

  updateDevice(id: number, payload: Partial<Device>): Observable<Device> {
    return this.http.patch<Device>(`/api/devices/${id}/`, payload);
  }

  deleteDevice(id: number): Observable<void> {
    return this.http.delete<void>(`/api/devices/${id}/`);
  }

  bulkApplyIntended(deviceIds: number[]): Observable<{
    created: { device_id: number; hostname: string; task_id: number }[];
    skipped: { device_id: number; hostname?: string; reason: string }[];
  }> {
    return this.http.post<{
      created: { device_id: number; hostname: string; task_id: number }[];
      skipped: { device_id: number; hostname?: string; reason: string }[];
    }>("/api/devices/bulk-apply-intended/", { device_ids: deviceIds });
  }

  testDeviceConnection(deviceId: number): Observable<DriverTestResult> {
    return this.http.post<DriverTestResult>(
      `/api/devices/${deviceId}/test-connection/`,
      {},
    );
  }

  syncDeviceRunningConfig(deviceId: number): Observable<{
    success: boolean;
    message: string;
    log: string;
    device: Device;
  }> {
    return this.http.post<{
      success: boolean;
      message: string;
      log: string;
      device: Device;
    }>(`/api/devices/${deviceId}/sync-running-config/`, {});
  }

  getDeviceDiff(deviceId: number): Observable<DeviceDiffResponse> {
    return this.http.get<DeviceDiffResponse>(`/api/devices/${deviceId}/diff/`);
  }

  getDeviceConfigHistory(deviceId: number): Observable<{
    snapshots: {
      id: number;
      captured_at: string;
      source: string;
      source_display: string;
    }[];
  }> {
    return this.http.get<{
      snapshots: {
        id: number;
        captured_at: string;
        source: string;
        source_display: string;
      }[];
    }>(`/api/devices/${deviceId}/config-history/`);
  }

  getDeviceConfigSnapshot(
    deviceId: number,
    snapshotId: number,
    compareWith?: number,
  ): Observable<DeviceDiffResponse & { snapshot: { content: string } }> {
    let params = new HttpParams().set("snapshot_id", snapshotId);
    if (compareWith) params = params.set("compare_with", compareWith);
    return this.http.get<
      DeviceDiffResponse & { snapshot: { content: string } }
    >(`/api/devices/${deviceId}/config-history/`, { params });
  }

  // Device revisions
  getDeviceRevisions(deviceId: number): Observable<ConfigurationRevision[]> {
    return this.http.get<ConfigurationRevision[]>(
      `/api/devices/${deviceId}/revisions/`,
    );
  }

  createDeviceRevision(
    deviceId: number,
    payload: { content: string; comment?: string },
  ): Observable<ConfigurationRevision> {
    return this.http.post<ConfigurationRevision>(
      `/api/devices/${deviceId}/revisions/`,
      payload,
    );
  }

  promoteDeviceRevision(
    deviceId: number,
    revisionId: number,
  ): Observable<PromoteRevisionResponse> {
    return this.http.post<PromoteRevisionResponse>(
      `/api/devices/${deviceId}/promote-revision/`,
      { revision_id: revisionId },
    );
  }

  getDeviceRevisionDiff(
    deviceId: number,
    revisionId?: number,
    compare: string = "running",
  ): Observable<ConfigurationRevisionDiffResponse> {
    return this.http.get<ConfigurationRevisionDiffResponse>(
      `/api/devices/${deviceId}/revisions/diff/`,
      { params: this.listParams({ revision: revisionId, compare }) },
    );
  }

  // Tasks
  getTasks(
    filters?: Record<string, string | number>,
  ): Observable<PaginatedResponse<TaskSummary>> {
    return this.http.get<PaginatedResponse<TaskSummary>>("/api/tasks/", {
      params: this.listParams(filters),
    });
  }

  createSteppedTask(payload: CreateSteppedTaskPayload): Observable<TaskDetail> {
    return this.http.post<TaskDetail>("/api/tasks/stepped/", payload);
  }

  createOsUpgradeTask(
    payload: CreateOsUpgradeTaskPayload,
  ): Observable<TaskDetail> {
    return this.http.post<TaskDetail>("/api/tasks/os-upgrade/", payload);
  }

  getTask(id: number): Observable<TaskDetail> {
    return this.http.get<TaskDetail>(`/api/tasks/${id}/`);
  }

  refreshTaskDiff(id: number): Observable<TaskDetail> {
    return this.http.post<TaskDetail>(`/api/tasks/${id}/refresh-diff/`, {});
  }

  cancelTask(id: number): Observable<TaskDetail> {
    return this.http.post<TaskDetail>(`/api/tasks/${id}/cancel/`, {});
  }

  rollbackTask(id: number): Observable<TaskDetail> {
    return this.http.post<TaskDetail>(`/api/tasks/${id}/rollback/`, {});
  }

  // Change Controls
  getChangeControls(
    status?: string,
    page?: number,
    search?: string,
  ): Observable<PaginatedResponse<ChangeControlSummary>> {
    return this.http.get<PaginatedResponse<ChangeControlSummary>>(
      "/api/change-controls/",
      {
        params: this.listParams({ status, page, search }),
      },
    );
  }

  getChangeControl(id: number): Observable<ChangeControlDetail> {
    return this.http.get<ChangeControlDetail>(`/api/change-controls/${id}/`);
  }

  createChangeControl(payload: {
    title: string;
    description?: string;
    task_ids: number[];
    execution_mode: ChangeControlExecutionMode;
  }): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      "/api/change-controls/",
      payload,
    );
  }

  updateCC(
    ccId: number,
    payload: { execution_mode: ChangeControlExecutionMode },
  ): Observable<ChangeControlDetail> {
    return this.http.patch<ChangeControlDetail>(
      `/api/change-controls/${ccId}/`,
      payload,
    );
  }

  reorderCCTasks(
    ccId: number,
    taskIds: number[],
  ): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/reorder-tasks/`,
      { task_ids: taskIds },
    );
  }

  addTasksToCC(
    ccId: number,
    taskIds: number[],
  ): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/add-tasks/`,
      { task_ids: taskIds },
    );
  }

  removeTaskFromCC(
    ccId: number,
    taskId: number,
  ): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/remove-task/`,
      { task_id: taskId },
    );
  }

  submitCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/submit/`,
      {},
    );
  }

  returnToDraftCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/return-to-draft/`,
      {},
    );
  }

  returnToReviewCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/return-to-review/`,
      {},
    );
  }

  approveCC(ccId: number, comment: string): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/approve/`,
      { comment },
    );
  }

  rejectCC(ccId: number, comment: string): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/reject/`,
      { comment },
    );
  }

  executeCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/execute/`,
      {},
    );
  }

  retryCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/retry/`,
      {},
    );
  }

  cancelCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(
      `/api/change-controls/${ccId}/cancel/`,
      {},
    );
  }

  // Users (admin)
  getUsers(
    page?: number,
    search?: string,
  ): Observable<PaginatedResponse<User>> {
    return this.http.get<PaginatedResponse<User>>("/api/users/", {
      params: this.listParams({ page, search }),
    });
  }

  createUser(payload: UserFormPayload): Observable<User> {
    return this.http.post<User>("/api/users/", payload);
  }

  updateUser(id: number, payload: UserFormPayload): Observable<User> {
    return this.http.patch<User>(`/api/users/${id}/`, payload);
  }

  // Roles (admin)
  getRoles(): Observable<Role[]> {
    return this.http.get<Role[]>("/api/roles/");
  }
}
