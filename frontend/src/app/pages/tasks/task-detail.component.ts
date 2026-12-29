import {
  ChangeDetectorRef,
  Component,
  OnDestroy,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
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

@Component({
  selector: "app-task-detail",
  standalone: true,
  imports: [
    CommonModule,
    RouterLink,
    ClarityModule,
    ClrIcon,
    DiffViewerComponent,
    BreadcrumbsComponent,
    TranslatePipe,
  ],
  templateUrl: "./task-detail.component.html",
})
export class TaskDetailComponent implements OnInit, OnDestroy {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(refreshIcon, undoIcon);
  }
  task: TaskDetail | null = null;
  loading = true;
  taskId = 0;
  wsConnected = false;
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

  ngOnInit(): void {
    this.taskId = Number(this.route.snapshot.paramMap.get("id"));
    this.load();
    this.connectWs();
  }

  ngOnDestroy(): void {
    this.disconnectWs();
  }

  load(): void {
    this.loading = true;
    this.api.getTask(this.taskId).subscribe({
      next: (detail) => {
        this.cdr.markForCheck();
        this.task = detail;
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
        this.toast.error(this.translate.instant("taskDetail.loadError"));
        this.router.navigate(["/tasks"]);
      },
    });
  }

  private connectWs(): void {
    this.disconnectWs();
    this.wsConnected = true;
    this.wsSub = this.ws.connectToTasks().subscribe({
      next: (event) => this.handleWsEvent(event),
      error: () => {
        this.cdr.markForCheck();
        this.wsConnected = false;
      },
      complete: () => {
        this.cdr.markForCheck();
        this.wsConnected = false;
      },
    });
  }

  private disconnectWs(): void {
    if (this.wsSub) {
      this.wsSub.unsubscribe();
      this.wsSub = null;
    }
    this.wsConnected = false;
  }

  private handleWsEvent(event: WsEvent): void {
    this.cdr.markForCheck();
    if (!this.task) return;
    if (event.type !== "task_status" && event.type !== "task_log") return;
    if (event.task_id !== this.task.id) return;
    if (event.type === "task_status") {
      this.task.status = event.status;
      this.task.status_display = event.status_display;
      this.task.error_message = event.error_message;
      if (event.execution_log) this.task.execution_log = event.execution_log;
      if (event.executed_at) this.task.executed_at = event.executed_at;
      if (event.diff_stats) this.task.diff_stats = event.diff_stats;
    } else if (event.type === "task_log") {
      this.task.execution_log = event.execution_log
        ? event.execution_log
        : `${this.task.execution_log || ""}\n${event.log_chunk}`.trim();
    }
  }

  refreshDiff(): void {
    if (!this.task) return;
    this.api.refreshTaskDiff(this.task.id).subscribe({
      next: (updated) => {
        this.cdr.markForCheck();
        this.task = updated;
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
    if (!this.task) return;
    if (
      !confirm(
        this.translate.instant("taskDetail.confirmCancel", {
          id: this.task.id,
        }),
      )
    )
      return;
    this.api.cancelTask(this.task.id).subscribe({
      next: (updated) => {
        this.cdr.markForCheck();
        this.task = updated;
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
    if (!this.task) return;
    this.api.rollbackTask(this.task.id).subscribe({
      next: (rb) => {
        this.cdr.markForCheck();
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
