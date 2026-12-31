import { Component, OnInit, inject, model, signal } from "@angular/core";
import { NgClass, SlicePipe } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClrDatagridModule, ClrModalModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  plusIcon,
  refreshIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  ChangeControlExecutionMode,
  ChangeControlSummary,
  TaskSummary,
} from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-change-controls",
  standalone: true,
  imports: [
    NgClass,
    SlicePipe,
    FormsModule,
    ClrDatagridModule,
    ClrModalModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./change-controls.component.html",
})
export class ChangeControlsComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(plusIcon, refreshIcon);
  }
  items = signal<ChangeControlSummary[]>([]);
  pendingTasks = signal<TaskSummary[]>([]);
  loading = signal(true);
  filterStatus = "";
  page = 1;
  totalCount = signal(0);
  hasNext = signal(false);
  hasPrevious = signal(false);

  createOpen = model(false);
  title = "";
  description = "";
  executionMode: ChangeControlExecutionMode = "sequential";
  selectedTaskIds = new Set<number>();
  saving = signal(false);

  filters = [
    { value: "", labelKey: "changeControls.filters.all" },
    { value: "draft", labelKey: "changeControls.filters.draft" },
    {
      value: "pending_approval",
      labelKey: "changeControls.filters.pending_approval",
    },
    { value: "approved", labelKey: "changeControls.filters.approved" },
    { value: "completed", labelKey: "changeControls.filters.completed" },
    {
      value: "completed_with_errors",
      labelKey: "changeControls.filters.completed_with_errors",
    },
    { value: "rejected", labelKey: "changeControls.filters.rejected" },
  ];

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.filterStatus = qp.get("status") || "";
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.api
      .getChangeControls(this.filterStatus || undefined, this.page)
      .subscribe({
        next: (res) => {
          this.items.set(res.results);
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

  setFilter(status: string): void {
    this.filterStatus = status;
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

  openCreateModal(): void {
    this.title = "";
    this.description = "";
    this.executionMode = "sequential";
    this.selectedTaskIds.clear();
    this.createOpen.set(true);
    this.api.getTasks({ unassigned: "1" }).subscribe({
      next: (res) => {
        this.pendingTasks.set(res.results);
      },
    });
  }

  toggleTask(id: number): void {
    if (this.selectedTaskIds.has(id)) this.selectedTaskIds.delete(id);
    else this.selectedTaskIds.add(id);
  }

  create(): void {
    if (!this.title.trim()) {
      this.toast.error(this.translate.instant("changeControls.titleRequired"));
      return;
    }
    this.saving.set(true);
    this.api
      .createChangeControl({
        title: this.title.trim(),
        description: this.description,
        task_ids: Array.from(this.selectedTaskIds),
        execution_mode: this.executionMode,
      })
      .subscribe({
        next: (cc) => {
          this.saving.set(false);
          this.createOpen.set(false);
          this.toast.success(
            this.translate.instant("changeControls.ccCreated", { id: cc.id }),
          );
          this.router.navigate(["/change-controls", cc.id]);
        },
        error: (err) => {
          this.saving.set(false);
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("changeControls.createError"),
          );
        },
      });
  }

  openDetail(id: number): void {
    this.router.navigate(["/change-controls", id]);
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
}
