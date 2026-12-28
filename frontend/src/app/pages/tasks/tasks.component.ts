import {
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnDestroy,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { Subscription } from "rxjs";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import { WebSocketService, WsEvent } from "../../services/websocket.service";
import { TaskDetail, TaskSummary } from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-tasks",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterLink,
    ClarityModule,
    DiffViewerComponent,
    PaginationComponent,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./tasks.component.html",
})
export class TasksComponent implements OnInit, OnDestroy {
  tasks: TaskSummary[] = [];
  selectedTasks: TaskSummary[] = [];
  loading = true;
  filterStatus = "";
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;
  private wsSub: Subscription | null = null;

  detailModalOpen = false;
  detailLoading = false;
  activeTask: TaskDetail | null = null;

  ccModalOpen = false;
  ccTitle = "";
  ccDescription = "";
  savingCC = false;

  statusFilters = [
    { value: "", label: "Toutes" },
    { value: "pending", label: "En attente" },
    { value: "in_change_control", label: "Dans un CC" },
    { value: "approved", label: "Approuvées" },
    { value: "running", label: "En cours" },
    { value: "completed", label: "Terminées" },
    { value: "failed", label: "Échouées" },
    { value: "superseded", label: "Remplacées" },
  ];

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private ws = inject(WebSocketService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get selectedPendingIds(): number[] {
    return this.selectedTasks
      .filter((t) => t.status === "pending")
      .map((t) => t.id);
  }

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.filterStatus = qp.get("status") || "";
    this.load();
    this.wsSub = this.ws.connectToTasks().subscribe({
      next: (event) => this.handleWsEvent(event),
      error: () => {
        // Non-fatal: manual refresh remains available.
      },
    });
  }

  ngOnDestroy(): void {
    if (this.wsSub) {
      this.wsSub.unsubscribe();
      this.wsSub = null;
    }
  }

  private handleWsEvent(event: WsEvent): void {
    if (event.type !== "task_status" && event.type !== "task_log") return;

    const row = this.tasks.find((t) => t.id === event.task_id);
    if (row && event.type === "task_status") {
      row.status = event.status;
      row.status_display = event.status_display;
      if (event.executed_at) row.executed_at = event.executed_at;
      if (event.diff_stats) row.diff_stats = event.diff_stats;
    }

    if (this.activeTask && this.activeTask.id === event.task_id) {
      if (event.type === "task_status") {
        this.activeTask.status = event.status;
        this.activeTask.status_display = event.status_display;
        this.activeTask.error_message = event.error_message;
        if (event.execution_log)
          this.activeTask.execution_log = event.execution_log;
        if (event.executed_at) this.activeTask.executed_at = event.executed_at;
      } else if (event.type === "task_log") {
        this.activeTask.execution_log = event.execution_log
          ? event.execution_log
          : `${this.activeTask.execution_log || ""}\n${event.log_chunk}`.trim();
      }
    }
  }

  setFilter(status: string): void {
    this.filterStatus = status;
    this.selectedTasks = [];
    this.page = 1;
    this.updateQueryParams();
    this.load();
  }

  onPageChange(page: number): void {
    this.page = page;
    this.updateQueryParams();
    this.load();
  }

  private updateQueryParams(): void {
    this.router.navigate([], {
      relativeTo: this.route,
      queryParams: {
        page: this.page > 1 ? this.page : null,
        status: this.filterStatus || null,
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
  }

  load(): void {
    this.loading = true;
    const filters: Record<string, string | number> = { page: this.page };
    if (this.filterStatus) filters["status"] = this.filterStatus;
    this.api.getTasks(filters).subscribe({
      next: (res) => {
        this.tasks = res.results;
        this.totalCount = res.count;
        this.hasNext = Boolean(res.next);
        this.hasPrevious = Boolean(res.previous);
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
  }

  openDetail(t: TaskSummary): void {
    this.detailModalOpen = true;
    this.detailLoading = true;
    this.activeTask = null;
    this.api.getTask(t.id).subscribe({
      next: (detail) => {
        this.activeTask = detail;
        this.detailLoading = false;
      },
      error: () => {
        this.detailLoading = false;
        this.toast.error("Impossible de charger le détail de la tâche.");
      },
    });
  }

  refreshDiff(t: TaskDetail): void {
    this.api.refreshTaskDiff(t.id).subscribe({
      next: (updated) => {
        this.activeTask = updated;
        this.toast.success("Diff recalculé depuis la configuration active.");
        this.load();
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail || "Erreur lors du rafraîchissement.",
        ),
    });
  }

  cancelTask(t: TaskDetail): void {
    if (!confirm(`Annuler la tâche #${t.id} ?`)) return;
    this.api.cancelTask(t.id).subscribe({
      next: (updated) => {
        this.activeTask = updated;
        this.toast.success("Tâche annulée.");
        this.load();
      },
      error: (err) =>
        this.toast.error(err?.error?.detail || "Impossible d'annuler."),
    });
  }

  createRollback(t: TaskDetail): void {
    this.api.rollbackTask(t.id).subscribe({
      next: (rb) => {
        this.toast.success(
          `Tâche de rollback #${rb.id} créée pour ${rb.device_hostname}.`,
        );
        this.detailModalOpen = false;
        this.load();
      },
      error: (err) =>
        this.toast.error(
          err?.error?.detail || "Erreur lors de la création du rollback.",
        ),
    });
  }

  openCreateCCModal(): void {
    this.ccTitle = "";
    this.ccDescription = "";
    this.ccModalOpen = true;
  }

  createCC(): void {
    if (!this.ccTitle.trim()) {
      this.toast.error("Le titre du Change Control est requis.");
      return;
    }
    this.savingCC = true;
    this.api
      .createChangeControl({
        title: this.ccTitle.trim(),
        description: this.ccDescription,
        task_ids: this.selectedPendingIds,
      })
      .subscribe({
        next: (cc) => {
          this.savingCC = false;
          this.ccModalOpen = false;
          this.toast.success(`Change Control CC-${cc.id} créé.`);
          this.router.navigate(["/change-controls", cc.id]);
        },
        error: (err) => {
          this.savingCC = false;
          this.toast.error(err?.error?.detail || "Erreur lors de la création.");
        },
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
