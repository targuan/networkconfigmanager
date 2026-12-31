import {
  Component,
  OnDestroy,
  OnInit,
  inject,
  model,
  signal,
} from "@angular/core";
import { DatePipe, NgClass } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClrDatagridModule, ClrModalModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  refreshIcon,
  shieldCheckIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { Subscription } from "rxjs";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import { WebSocketService, WsEvent } from "../../services/websocket.service";
import { TaskDetail, TaskSummary } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-tasks",
  standalone: true,
  imports: [
    DatePipe,
    NgClass,
    FormsModule,
    RouterLink,
    ClrDatagridModule,
    ClrModalModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./tasks.component.html",
})
export class TasksComponent implements OnInit, OnDestroy {
  constructor() {
    ClarityIcons.addIcons(refreshIcon, shieldCheckIcon);
  }
  tasks = signal<TaskSummary[]>([]);
  selectedTasks: TaskSummary[] = [];
  loading = signal(true);
  filterStatus = "";
  page = 1;
  totalCount = signal(0);
  hasNext = signal(false);
  hasPrevious = signal(false);
  private wsSub: Subscription | null = null;

  ccModalOpen = model(false);
  ccTitle = "";
  ccDescription = "";
  savingCC = signal(false);

  statusFilters = [
    { value: "", labelKey: "tasks.filters.all" },
    { value: "pending", labelKey: "tasks.filters.pending" },
    { value: "in_change_control", labelKey: "tasks.filters.in_change_control" },
    { value: "approved", labelKey: "tasks.filters.approved" },
    { value: "running", labelKey: "tasks.filters.running" },
    { value: "completed", labelKey: "tasks.filters.completed" },
    { value: "failed", labelKey: "tasks.filters.failed" },
    { value: "superseded", labelKey: "tasks.filters.superseded" },
  ];

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private ws = inject(WebSocketService);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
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

    if (event.type === "task_status") {
      this.tasks.update((tasks) =>
        tasks.map((t) =>
          t.id === event.task_id
            ? {
                ...t,
                status: event.status,
                status_display: event.status_display,
                executed_at: event.executed_at ?? t.executed_at,
                diff_stats: event.diff_stats ?? t.diff_stats,
              }
            : t,
        ),
      );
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
    this.loading.set(true);
    const filters: Record<string, string | number> = { page: this.page };
    if (this.filterStatus) filters["status"] = this.filterStatus;
    this.api.getTasks(filters).subscribe({
      next: (res) => {
        this.tasks.set(res.results);
        this.totalCount.set(res.count);
        this.hasNext.set(Boolean(res.next));
        this.hasPrevious.set(Boolean(res.previous));
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
      },
    });
  }

  openDetail(t: TaskSummary): void {
    this.router.navigate(["/tasks", t.id]);
  }

  openCreateCCModal(): void {
    this.ccTitle = "";
    this.ccDescription = "";
    this.ccModalOpen.set(true);
  }

  createCC(): void {
    if (!this.ccTitle.trim()) {
      this.toast.error(this.translate.instant("tasks.titleRequired"));
      return;
    }
    this.savingCC.set(true);
    this.api
      .createChangeControl({
        title: this.ccTitle.trim(),
        description: this.ccDescription,
        task_ids: this.selectedPendingIds,
        execution_mode: "sequential",
      })
      .subscribe({
        next: (cc) => {
          this.savingCC.set(false);
          this.ccModalOpen.set(false);
          this.toast.success(
            this.translate.instant("tasks.ccCreated", { id: cc.id }),
          );
          this.router.navigate(["/change-controls", cc.id]);
        },
        error: (err) => {
          this.savingCC.set(false);
          this.toast.error(
            err?.error?.detail || this.translate.instant("tasks.createError"),
          );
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
