import { Injectable, inject } from "@angular/core";
import { Observable } from "rxjs";
import { AuthService } from "./auth.service";
import {
  ChangeControlStatus,
  DiffStats,
  TaskStatus,
} from "../models/api.models";

export interface WsTaskStatusEvent {
  type: "task_status";
  task_id: number;
  change_control_id: number | null;
  device_id: number;
  device_hostname: string;
  status: TaskStatus;
  status_display: string;
  execution_log: string;
  error_message: string;
  diff_stats: DiffStats;
  executed_at: string | null;
}

export interface WsTaskLogEvent {
  type: "task_log";
  task_id: number;
  change_control_id: number | null;
  device_hostname: string;
  log_chunk: string;
  execution_log: string;
}

export interface WsChangeControlEvent {
  type: "cc_status" | "cc_finished";
  change_control_id: number;
  status: ChangeControlStatus;
  status_display: string;
  celery_task_id: string;
  message: string;
}

export type WsEvent = WsTaskStatusEvent | WsTaskLogEvent | WsChangeControlEvent;

@Injectable({ providedIn: "root" })
export class WebSocketService {
  private auth = inject(AuthService);

  private buildUrl(path: string): string {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const token = this.auth.token;
    const query = token ? `?token=${encodeURIComponent(token)}` : "";
    return `${protocol}//${window.location.host}${path}${query}`;
  }

  private connect(path: string): Observable<WsEvent> {
    return new Observable<WsEvent>((observer) => {
      const socket = new WebSocket(this.buildUrl(path));

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data) as WsEvent;
          observer.next(data);
        } catch {
          // Ignore malformed payloads
        }
      };

      socket.onerror = (err) => {
        observer.error(err);
      };

      socket.onclose = () => {
        observer.complete();
      };

      return () => {
        if (
          socket.readyState === WebSocket.OPEN ||
          socket.readyState === WebSocket.CONNECTING
        ) {
          socket.close();
        }
      };
    });
  }

  connectToTasks(): Observable<WsEvent> {
    return this.connect("/ws/tasks/");
  }

  connectToTask(taskId: number): Observable<WsEvent> {
    return this.connect(`/ws/tasks/${taskId}/`);
  }

  connectToChangeControl(ccId: number): Observable<WsEvent> {
    return this.connect(`/ws/change-controls/${ccId}/`);
  }
}
