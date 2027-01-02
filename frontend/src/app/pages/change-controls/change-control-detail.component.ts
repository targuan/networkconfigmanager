import {
  Component,
  DestroyRef,
  OnDestroy,
  OnInit,
  inject,
  model,
  signal,
} from "@angular/core";
import { takeUntilDestroyed } from "@angular/core/rxjs-interop";
import { DatePipe, NgClass } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClrAlertModule, ClrModalModule } from "@clr/angular";
import { ClrAccordionModule } from "@clr/angular/accordion";
import {
  ClarityIcons,
  ClrIcon,
  angleIcon,
  checkCircleIcon,
  playIcon,
  plusIcon,
  refreshIcon,
  timesCircleIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { Subscription } from "rxjs";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import { WebSocketService, WsEvent } from "../../services/websocket.service";
import {
  ChangeControlDetail,
  ChangeControlExecutionMode,
  TaskSummary,
} from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";
import { TaskStepsComponent } from "../../components/task-steps/task-steps.component";

@Component({
  selector: "app-change-control-detail",
  standalone: true,
  imports: [
    DatePipe,
    NgClass,
    FormsModule,
    ClrAlertModule,
    ClrAccordionModule,
    ClrModalModule,
    ClrIcon,
    DiffViewerComponent,
    BreadcrumbsComponent,
    TaskStepsComponent,
    TranslatePipe,
  ],
  templateUrl: "./change-control-detail.component.html",
})
export class ChangeControlDetailComponent implements OnInit, OnDestroy {
  constructor() {
    ClarityIcons.addIcons(
      angleIcon,
      checkCircleIcon,
      playIcon,
      plusIcon,
      refreshIcon,
      timesCircleIcon,
    );
  }
  ccId = 0;
  cc = signal<ChangeControlDetail | null>(null);
  loading = signal(true);
  actionBusy = signal(false);
  wsConnected = signal(false);
  private wsSub: Subscription | null = null;

  diffsReviewed = false;
  reviewComment = "";

  addModalOpen = model(false);
  availableTasks = signal<TaskSummary[]>([]);
  toAddIds = new Set<number>();
  draggingTaskId: number | null = null;
  dragOverTaskId: number | null = null;
  collapsedTaskIds = signal<ReadonlySet<number>>(new Set());

  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private ws = inject(WebSocketService);
  private translate = inject(TranslateService);
  private destroyRef = inject(DestroyRef);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  get canApprove(): boolean {
    return Boolean(this.auth.currentUser()?.can_approve_cc);
  }

  ngOnInit(): void {
    this.route.paramMap
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((params) => {
        this.disconnectWs();
        this.ccId = Number(params.get("id"));
        this.load();
        this.connectWs();
      });
  }

  ngOnDestroy(): void {
    this.disconnectWs();
  }

  private connectWs(): void {
    this.disconnectWs();
    this.wsConnected.set(true);
    this.wsSub = this.ws.connectToChangeControl(this.ccId).subscribe({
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
    const cc = this.cc();
    if (!cc) return;

    if (event.type === "cc_status" || event.type === "cc_finished") {
      if (event.change_control_id !== cc.id) return;
      this.cc.update((c) =>
        c && c.id === event.change_control_id
          ? {
              ...c,
              status: event.status,
              status_display: event.status_display,
              celery_task_id: event.celery_task_id || c.celery_task_id,
            }
          : c,
      );
      if (event.type === "cc_finished") {
        if (event.status === "completed") {
          this.toast.success(
            this.translate.instant("ccDetail.executedSuccess"),
          );
        } else if (event.status === "completed_with_errors") {
          this.toast.error(
            this.translate.instant("ccDetail.executedWithErrors"),
          );
        }
      }
      if (event.type === "cc_finished" || event.status === "pending_approval") {
        this.load();
      }
      return;
    }

    if (event.type !== "task_status" && event.type !== "task_log") return;

    if (event.type === "task_status") {
      this.cc.update((c) =>
        c
          ? {
              ...c,
              tasks: c.tasks.map((t) =>
                t.id === event.task_id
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
              ),
            }
          : c,
      );
      this.load();
    } else if (event.type === "task_log") {
      this.cc.update((c) =>
        c
          ? {
              ...c,
              tasks: c.tasks.map((t) =>
                t.id === event.task_id
                  ? {
                      ...t,
                      execution_log: event.execution_log
                        ? event.execution_log
                        : `${t.execution_log || ""}\n${event.log_chunk}`.trim(),
                    }
                  : t,
              ),
            }
          : c,
      );
    }
  }

  load(): void {
    this.loading.set(true);
    this.api.getChangeControl(this.ccId).subscribe({
      next: (data) => {
        this.cc.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.disconnectWs();
        this.toast.error(this.translate.instant("ccDetail.notFound"));
        this.router.navigate(["/change-controls"]);
      },
    });
  }

  stepClass(step: number): string {
    const cc = this.cc();
    if (!cc) return "";
    const s = cc.status;
    if (s === "rejected" || s === "cancelled") {
      return step === 1 ? "done" : step === 2 ? "error" : "";
    }
    if (s === "completed_with_errors") {
      return step < 4 ? "done" : "error";
    }
    const map: Record<string, number> = {
      draft: 1,
      pending_approval: 2,
      approved: 3,
      executing: 4,
      completed: 5,
    };
    const current = map[s] || 1;
    if (step < current) return "done";
    if (step === current) return "active";
    return "";
  }

  openAddTasksModal(): void {
    this.toAddIds.clear();
    this.addModalOpen.set(true);
    this.api.getTasks({ unassigned: "1" }).subscribe({
      next: (res) => {
        this.availableTasks.set(res.results);
      },
    });
  }

  toggleAdd(id: number): void {
    if (this.toAddIds.has(id)) this.toAddIds.delete(id);
    else this.toAddIds.add(id);
  }

  confirmAddTasks(): void {
    this.api.addTasksToCC(this.ccId, Array.from(this.toAddIds)).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.addModalOpen.set(false);
        this.toast.success(this.translate.instant("ccDetail.tasksAdded"));
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.addError"),
        ),
    });
  }

  removeTask(taskId: number): void {
    this.api.removeTaskFromCC(this.ccId, taskId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.toast.success(
          this.translate.instant("ccDetail.taskRemoved", { id: taskId }),
        );
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.genericError"),
        ),
    });
  }

  isTaskCollapsed(taskId: number): boolean {
    return this.collapsedTaskIds().has(taskId);
  }

  onTaskPanelOpenChange(taskId: number, open: boolean): void {
    this.collapsedTaskIds.update((collapsed) => {
      const updated = new Set(collapsed);
      if (open) updated.delete(taskId);
      else updated.add(taskId);
      return updated;
    });
  }

  collapseAllTasks(): void {
    const cc = this.cc();
    if (cc) {
      this.collapsedTaskIds.set(new Set(cc.tasks.map((task) => task.id)));
    }
  }

  expandAllTasks(): void {
    this.collapsedTaskIds.set(new Set());
  }

  allTasksCollapsed(): boolean {
    const cc = this.cc();
    const collapsed = this.collapsedTaskIds();
    return Boolean(
      cc?.tasks.length && cc.tasks.every((task) => collapsed.has(task.id)),
    );
  }

  allTasksExpanded(): boolean {
    const cc = this.cc();
    const collapsed = this.collapsedTaskIds();
    return Boolean(
      cc?.tasks.length && cc.tasks.every((task) => !collapsed.has(task.id)),
    );
  }

  onTaskDragStart(event: DragEvent, taskId: number): void {
    const cc = this.cc();
    if (!cc || cc.status !== "draft" || !this.canEdit || this.actionBusy()) {
      event.preventDefault();
      return;
    }
    this.draggingTaskId = taskId;
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", String(taskId));
    }
  }

  onTaskDragOver(event: DragEvent, taskId: number): void {
    if (this.draggingTaskId === null || this.draggingTaskId === taskId) return;
    event.preventDefault();
    this.dragOverTaskId = taskId;
    if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
  }

  onTaskDrop(event: DragEvent, targetTaskId: number): void {
    event.preventDefault();
    const sourceTaskId = this.draggingTaskId;
    this.onTaskDragEnd();
    if (sourceTaskId === null || sourceTaskId === targetTaskId) return;
    const cc = this.cc();
    if (!cc) return;
    const tasks = [...cc.tasks];
    const sourceIndex = tasks.findIndex((task) => task.id === sourceTaskId);
    const targetIndex = tasks.findIndex((task) => task.id === targetTaskId);
    if (sourceIndex < 0 || targetIndex < 0) return;
    const [moved] = tasks.splice(sourceIndex, 1);
    tasks.splice(targetIndex, 0, moved);
    this.reorderTasks(tasks.map((task) => task.id));
  }

  onTaskDragEnd(): void {
    this.draggingTaskId = null;
    this.dragOverTaskId = null;
  }

  private reorderTasks(taskIds: number[]): void {
    this.actionBusy.set(true);
    this.api.reorderCCTasks(this.ccId, taskIds).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(this.translate.instant("ccDetail.tasksReordered"));
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.genericError"),
        );
        this.load();
      },
    });
  }

  submitForApproval(): void {
    this.actionBusy.set(true);
    this.api.submitCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(this.translate.instant("ccDetail.submittedSuccess"));
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.submitError"),
        );
      },
    });
  }

  updateExecutionMode(mode: ChangeControlExecutionMode): void {
    this.actionBusy.set(true);
    this.api.updateCC(this.ccId, { execution_mode: mode }).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(
          this.translate.instant("ccDetail.executionModeUpdated"),
        );
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("ccDetail.executionModeError"),
        );
      },
    });
  }

  returnToDraft(): void {
    if (!confirm(this.translate.instant("ccDetail.confirmReturnToDraft")))
      return;
    this.actionBusy.set(true);
    this.api.returnToDraftCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(this.translate.instant("ccDetail.returnedToDraft"));
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.returnError"),
        );
      },
    });
  }

  returnToReview(): void {
    if (!confirm(this.translate.instant("ccDetail.confirmReturnToReview")))
      return;
    this.actionBusy.set(true);
    this.api.returnToReviewCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(this.translate.instant("ccDetail.returnedToReview"));
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.returnError"),
        );
      },
    });
  }

  approve(): void {
    this.actionBusy.set(true);
    this.api.approveCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.success(this.translate.instant("ccDetail.approvedSuccess"));
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.approveError"),
        );
      },
    });
  }

  reject(): void {
    if (!this.reviewComment.trim()) {
      this.toast.error(this.translate.instant("ccDetail.rejectReasonRequired"));
      return;
    }
    this.actionBusy.set(true);
    this.api.rejectCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.show(
          this.translate.instant("ccDetail.rejectedSuccess"),
          "warning",
        );
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.rejectError"),
        );
      },
    });
  }

  execute(): void {
    if (!confirm(this.translate.instant("ccDetail.confirmExecute"))) return;
    this.actionBusy.set(true);
    this.api.executeCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        if (updated.status === "executing") {
          this.toast.show(this.translate.instant("ccDetail.queued"), "info");
          if (!this.wsConnected()) {
            this.connectWs();
          }
        } else if (updated.status === "completed") {
          this.toast.success(
            this.translate.instant("ccDetail.executedSuccess"),
          );
        } else {
          this.toast.error(
            this.translate.instant("ccDetail.executedWithErrors"),
          );
        }
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.executeError"),
        );
      },
    });
  }

  retry(): void {
    if (!confirm(this.translate.instant("ccDetail.confirmRetry"))) return;
    this.actionBusy.set(true);
    this.api.retryCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        if (updated.status === "executing") {
          this.toast.show(
            this.translate.instant("ccDetail.retryQueued"),
            "info",
          );
          if (!this.wsConnected()) {
            this.connectWs();
          }
        } else if (updated.status === "completed") {
          this.toast.success(
            this.translate.instant("ccDetail.executedSuccess"),
          );
        } else {
          this.toast.error(
            this.translate.instant("ccDetail.executedWithErrors"),
          );
        }
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.retryError"),
        );
      },
    });
  }

  cancel(): void {
    const confirmationKey =
      this.cc()?.status === "executing"
        ? "ccDetail.confirmCancelExecuting"
        : "ccDetail.confirmCancel";
    if (!confirm(this.translate.instant(confirmationKey))) return;
    this.actionBusy.set(true);
    this.api.cancelCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc.set(updated);
        this.actionBusy.set(false);
        this.toast.show(this.translate.instant("ccDetail.cancelled"), "info");
      },
      error: (err) => {
        this.actionBusy.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("ccDetail.cancelError"),
        );
      },
    });
  }

  statusClass(status: string): string {
    switch (status) {
      case "approved":
      case "completed":
        return "label-success";
      case "pending_approval":
      case "executing":
        return "label-warning";
      case "rejected":
      case "completed_with_errors":
        return "label-danger";
      default:
        return "label-info";
    }
  }

  taskStatusClass(status: string): string {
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
