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
import {
  CreateOsUpgradeTaskPayload,
  CreateSteppedTaskPayload,
  Device,
  TaskDetail,
  TaskKind,
  TaskStepWaitCondition,
  TaskSummary,
} from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

interface StepDraft {
  kind: "action" | "wait";
  handler: string;
  wait_condition: TaskStepWaitCondition;
  wait_seconds: number;
  probe_interval_seconds: number;
  max_wait_seconds: number;
}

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

  steppedModalOpen = model(false);
  steppedSaving = signal(false);
  steppedDevices = signal<Device[]>([]);
  steppedDeviceId = 0;
  steppedKind: Extract<TaskKind, "custom" | "os_upgrade"> = "custom";
  steppedDescription = "";
  steppedStart = false;
  osImageUrl = "";
  osTargetVersion = "";
  osBootVariable = "boot system";
  osProbeIntervalSeconds = 5;
  osMaxWaitSeconds = 300;
  stepDrafts = signal<StepDraft[]>([]);

  statusFilters = [
    { value: "", labelKey: "tasks.filters.all" },
    { value: "pending", labelKey: "tasks.filters.pending" },
    { value: "in_change_control", labelKey: "tasks.filters.in_change_control" },
    { value: "approved", labelKey: "tasks.filters.approved" },
    { value: "running", labelKey: "tasks.filters.running" },
    { value: "waiting", labelKey: "tasks.filters.waiting" },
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

  private newStep(kind: "action" | "wait"): StepDraft {
    return {
      kind,
      handler: "noop",
      wait_condition: "time",
      wait_seconds: 60,
      probe_interval_seconds: 5,
      max_wait_seconds: 300,
    };
  }

  openSteppedModal(): void {
    this.steppedDeviceId = 0;
    this.steppedKind = "custom";
    this.steppedDescription = "";
    this.steppedStart = false;
    this.osImageUrl = "";
    this.osTargetVersion = "";
    this.osBootVariable = "boot system";
    this.osProbeIntervalSeconds = 5;
    this.osMaxWaitSeconds = 300;
    this.stepDrafts.set([this.newStep("action")]);
    this.steppedModalOpen.set(true);
    this.api.getDevices({ page: 1 }).subscribe({
      next: (res) => {
        this.steppedDevices.set(res.results);
        if (!this.steppedDeviceId && res.results.length > 0) {
          this.steppedDeviceId = res.results[0].id;
        }
      },
      error: () => {
        this.toast.error(this.translate.instant("tasks.createError"));
      },
    });
  }

  addStep(kind: "action" | "wait"): void {
    this.stepDrafts.update((drafts) => [...drafts, this.newStep(kind)]);
  }

  removeStep(index: number): void {
    this.stepDrafts.update((drafts) =>
      drafts.filter((_, draftIndex) => draftIndex !== index),
    );
  }

  onStepKindChange(step: StepDraft): void {
    if (step.kind === "action" && !step.handler) {
      step.handler = "noop";
    }
  }

  canCreateStepped(): boolean {
    if (!this.steppedDeviceId || this.steppedSaving()) {
      return false;
    }
    if (this.steppedKind === "os_upgrade") {
      return (
        this.osImageUrl.trim().length > 0 &&
        this.osTargetVersion.trim().length > 0 &&
        this.osBootVariable.trim().length > 0 &&
        Number(this.osProbeIntervalSeconds) > 0 &&
        Number(this.osMaxWaitSeconds) > 0
      );
    }
    const drafts = this.stepDrafts();
    return (
      drafts.length > 0 &&
      drafts.every((step) =>
        step.kind === "action"
          ? step.handler.trim().length > 0
          : step.wait_condition === "device_reachable" || step.wait_seconds > 0,
      )
    );
  }

  createSteppedTask(): void {
    if (!this.canCreateStepped()) {
      return;
    }
    const request =
      this.steppedKind === "os_upgrade"
        ? this.api.createOsUpgradeTask({
            device: this.steppedDeviceId,
            image_url: this.osImageUrl.trim(),
            target_version: this.osTargetVersion.trim(),
            boot_variable: this.osBootVariable.trim(),
            description: this.steppedDescription.trim(),
            start: this.steppedStart,
            probe_interval_seconds: Number(this.osProbeIntervalSeconds),
            max_wait_seconds: Number(this.osMaxWaitSeconds),
          } satisfies CreateOsUpgradeTaskPayload)
        : this.api.createSteppedTask({
            device: this.steppedDeviceId,
            kind: this.steppedKind,
            description: this.steppedDescription.trim(),
            start: this.steppedStart,
            steps: this.stepDrafts().map((step) =>
              step.kind === "action"
                ? { kind: "action", handler: step.handler.trim() }
                : {
                    kind: "wait",
                    wait_condition: step.wait_condition,
                    ...(step.wait_condition === "time"
                      ? { wait_seconds: step.wait_seconds }
                      : {
                          probe_interval_seconds: step.probe_interval_seconds,
                          max_wait_seconds: step.max_wait_seconds,
                        }),
                  },
            ),
          } satisfies CreateSteppedTaskPayload);
    this.steppedSaving.set(true);
    request.subscribe({
      next: (task) => {
        this.steppedSaving.set(false);
        this.steppedModalOpen.set(false);
        this.toast.success(
          this.translate.instant("tasks.steppedCreated", { id: task.id }),
        );
        this.router.navigate(["/tasks", task.id]);
      },
      error: (err) => {
        this.steppedSaving.set(false);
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
