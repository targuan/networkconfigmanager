import { Component, OnDestroy, OnInit, inject, signal } from "@angular/core";
import { NgClass } from "@angular/common";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClrAlertModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  refreshIcon,
  undoIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { Subscription } from "rxjs";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import { WebSocketService, WsEvent } from "../../services/websocket.service";
import { TaskDetail } from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";
import { TaskStepsComponent } from "../../components/task-steps/task-steps.component";

@Component({
  selector: "app-task-detail",
  standalone: true,
  imports: [
    NgClass,
    RouterLink,
    ClrAlertModule,
    ClrIcon,
    DiffViewerComponent,
    BreadcrumbsComponent,
    TaskStepsComponent,
    TranslatePipe,
  ],
  templateUrl: "./task-detail.component.html",
})
export class TaskDetailComponent implements OnInit, OnDestroy {
  constructor() {
    ClarityIcons.addIcons(refreshIcon, undoIcon);
  }
  task = signal<TaskDetail | null>(null);
  loading = signal(true);
  taskId = 0;
  wsConnected = signal(false);
  private wsSub: Subscription | null = null;

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private ws = inject(WebSocketService);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  get canApprove(): boolean {
    return Boolean(this.auth.currentUser()?.can_approve_cc);
  }

  ngOnInit(): void {
    this.taskId = Number(this.route.snapshot.paramMap.get("id"));
    this.load();
    this.connectWs();
  }

  ngOnDestroy(): void {
    this.disconnectWs();
  }

  load(): void {
    this.loading.set(true);
    this.api.getTask(this.taskId).subscribe({
      next: (detail) => {
        this.task.set(detail);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.toast.error(this.translate.instant("taskDetail.loadError"));
        this.router.navigate(["/tasks"]);
      },
    });
  }

  private connectWs(): void {
    this.disconnectWs();
    this.wsConnected.set(true);
    this.wsSub = this.ws.connectToTasks().subscribe({
      next: (event) => this.handleWsEvent(event),
      error: () => {
        this.wsConnected.set(false);
      },
      complete: () => {
        this.wsConnected.set(false);
      },
    });
  }

  private disconnectWs(): void {
    if (this.wsSub) {
      this.wsSub.unsubscribe();
      this.wsSub = null;
    }
    this.wsConnected.set(false);
  }

  private handleWsEvent(event: WsEvent): void {
    if (event.type !== "task_status" && event.type !== "task_log") return;
    const task = this.task();
    if (!task || event.task_id !== task.id) return;
    if (event.type === "task_status") {
      this.task.update((t) =>
        t && t.id === event.task_id
          ? {
              ...t,
              status: event.status,
              status_display: event.status_display,
              error_message: event.error_message,
              execution_log: event.execution_log || t.execution_log,
              executed_at: event.executed_at ?? t.executed_at,
              diff_stats: event.diff_stats ?? t.diff_stats,
            }
          : t,
      );
      this.load();
    } else if (event.type === "task_log") {
      this.task.update((t) =>
        t && t.id === event.task_id
          ? {
              ...t,
              execution_log: event.execution_log
                ? event.execution_log
                : `${t.execution_log || ""}\n${event.log_chunk}`.trim(),
            }
          : t,
      );
    }
  }

  refreshDiff(): void {
    const task = this.task();
    if (!task) return;
    this.api.refreshTaskDiff(task.id).subscribe({
      next: (updated) => {
        this.task.set(updated);
        this.toast.success(this.translate.instant("taskDetail.diffRefreshed"));
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("taskDetail.refreshError"),
        ),
    });
  }

  cancelTask(): void {
    const task = this.task();
    if (!task) return;
    const confirmationKey =
      task.status === "running" || task.status === "waiting"
        ? "taskDetail.confirmCancelRunning"
        : "taskDetail.confirmCancel";
    if (
      !confirm(
        this.translate.instant(confirmationKey, {
          id: task.id,
        }),
      )
    )
      return;
    this.api.cancelTask(task.id).subscribe({
      next: (updated) => {
        this.task.set(updated);
        this.toast.success(this.translate.instant("taskDetail.cancelled"));
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("taskDetail.cancelError"),
        ),
    });
  }

  createRollback(): void {
    const task = this.task();
    if (!task) return;
    this.api.rollbackTask(task.id).subscribe({
      next: (rb) => {
        this.toast.success(
          this.translate.instant("taskDetail.rollbackCreated", {
            id: rb.id,
            hostname: rb.device_hostname,
          }),
        );
        this.router.navigate(["/tasks", rb.id]);
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("taskDetail.rollbackError"),
        ),
    });
  }

  statusBadgeClass(status: string): string {
    switch (status) {
      case "completed":
      case "approved":
        return "label-success";
      case "pending":
      case "running":
      case "waiting":
        return "label-warning";
      case "failed":
        return "label-danger";
      case "in_change_control":
        return "label-info";
      default:
        return "";
    }
  }
}
