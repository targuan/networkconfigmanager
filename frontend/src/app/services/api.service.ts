import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  ChangeControlDetail,
  ChangeControlSummary,
  Configlet,
  ConfigletRevision,
  DashboardStats,
  Device,
  DeviceDiffResponse,
  DriverTestResult,
  TaskDetail,
  TaskSummary,
  User,
} from '../models/api.models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  constructor(private http: HttpClient) {}

  getDashboardStats(): Observable<DashboardStats> {
    return this.http.get<DashboardStats>('/api/dashboard/stats/');
  }

  // Devices
  getDevices(filters?: Record<string, string>): Observable<Device[]> {
    let params = new HttpParams();
    if (filters) {
      Object.entries(filters).forEach(([k, v]) => {
        if (v) params = params.set(k, v);
      });
    }
    return this.http.get<Device[]>('/api/devices/', { params });
  }

  createDevice(payload: Partial<Device>): Observable<Device> {
    return this.http.post<Device>('/api/devices/', payload);
  }

  updateDevice(id: number, payload: Partial<Device>): Observable<Device> {
    return this.http.patch<Device>(`/api/devices/${id}/`, payload);
  }

  deleteDevice(id: number): Observable<void> {
    return this.http.delete<void>(`/api/devices/${id}/`);
  }

  assignConfiglet(deviceId: number, configletId: number | null): Observable<{ device: Device; task: TaskDetail }> {
    return this.http.post<{ device: Device; task: TaskDetail }>(
      `/api/devices/${deviceId}/assign-configlet/`,
      { configlet_id: configletId }
    );
  }

  testDeviceConnection(deviceId: number): Observable<DriverTestResult> {
    return this.http.post<DriverTestResult>(`/api/devices/${deviceId}/test-connection/`, {});
  }

  syncDeviceRunningConfig(deviceId: number): Observable<{ success: boolean; message: string; log: string; device: Device }> {
    return this.http.post<{ success: boolean; message: string; log: string; device: Device }>(
      `/api/devices/${deviceId}/sync-running-config/`,
      {}
    );
  }

  getDeviceDiff(deviceId: number): Observable<DeviceDiffResponse> {
    return this.http.get<DeviceDiffResponse>(`/api/devices/${deviceId}/diff/`);
  }

  // Configlets
  getConfiglets(platform?: string): Observable<Configlet[]> {
    let params = new HttpParams();
    if (platform) params = params.set('platform', platform);
    return this.http.get<Configlet[]>('/api/configlets/', { params });
  }

  createConfiglet(payload: Partial<Configlet> & { comment?: string }): Observable<Configlet> {
    return this.http.post<Configlet>('/api/configlets/', payload);
  }

  updateConfiglet(id: number, payload: Partial<Configlet> & { comment?: string }): Observable<Configlet> {
    return this.http.patch<Configlet>(`/api/configlets/${id}/`, payload);
  }

  deleteConfiglet(id: number): Observable<void> {
    return this.http.delete<void>(`/api/configlets/${id}/`);
  }

  getConfigletRevisions(id: number): Observable<ConfigletRevision[]> {
    return this.http.get<ConfigletRevision[]>(`/api/configlets/${id}/revisions/`);
  }

  // Tasks
  getTasks(filters?: Record<string, string>): Observable<TaskSummary[]> {
    let params = new HttpParams();
    if (filters) {
      Object.entries(filters).forEach(([k, v]) => {
        if (v) params = params.set(k, v);
      });
    }
    return this.http.get<TaskSummary[]>('/api/tasks/', { params });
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
  getChangeControls(status?: string): Observable<ChangeControlSummary[]> {
    let params = new HttpParams();
    if (status) params = params.set('status', status);
    return this.http.get<ChangeControlSummary[]>('/api/change-controls/', { params });
  }

  getChangeControl(id: number): Observable<ChangeControlDetail> {
    return this.http.get<ChangeControlDetail>(`/api/change-controls/${id}/`);
  }

  createChangeControl(payload: { title: string; description?: string; task_ids: number[] }): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>('/api/change-controls/', payload);
  }

  addTasksToCC(ccId: number, taskIds: number[]): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/add-tasks/`, { task_ids: taskIds });
  }

  removeTaskFromCC(ccId: number, taskId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/remove-task/`, { task_id: taskId });
  }

  submitCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/submit/`, {});
  }

  approveCC(ccId: number, comment: string): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/approve/`, { comment });
  }

  rejectCC(ccId: number, comment: string): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/reject/`, { comment });
  }

  executeCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/execute/`, {});
  }

  cancelCC(ccId: number): Observable<ChangeControlDetail> {
    return this.http.post<ChangeControlDetail>(`/api/change-controls/${ccId}/cancel/`, {});
  }

  // Users (admin)
  getUsers(): Observable<User[]> {
    return this.http.get<User[]>('/api/users/');
  }
}
