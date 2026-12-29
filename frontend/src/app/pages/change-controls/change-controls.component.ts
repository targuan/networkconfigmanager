import {
  ChangeDetectorRef,
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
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
import { ChangeControlSummary, TaskSummary } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-change-controls",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./change-controls.component.html",
})
export class ChangeControlsComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(plusIcon, refreshIcon);
  }
  items: ChangeControlSummary[] = [];
  pendingTasks: TaskSummary[] = [];
  loading = true;
  filterStatus = "";
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;

  createOpen = false;
  title = "";
  description = "";
  selectedTaskIds = new Set<number>();
  saving = false;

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
    this.loading = true;
    this.api
      .getChangeControls(this.filterStatus || undefined, this.page)
      .subscribe({
        next: (res) => {
          this.cdr.markForCheck();
          this.items = res.results;
          this.totalCount = res.count;
          this.hasNext = Boolean(res.next);
          this.hasPrevious = Boolean(res.previous);
          this.loading = false;
        },
        error: () => {
          this.cdr.markForCheck();
          this.loading = false;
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
    this.selectedTaskIds.clear();
    this.createOpen = true;
    this.api.getTasks({ unassigned: "1" }).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.pendingTasks = res.results;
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
    this.saving = true;
    this.api
      .createChangeControl({
        title: this.title.trim(),
        description: this.description,
        task_ids: Array.from(this.selectedTaskIds),
      })
      .subscribe({
        next: (cc) => {
          this.cdr.markForCheck();
          this.saving = false;
          this.createOpen = false;
          this.toast.success(
            this.translate.instant("changeControls.ccCreated", { id: cc.id }),
          );
          this.router.navigate(["/change-controls", cc.id]);
        },
        error: (err) => {
          this.cdr.markForCheck();
          this.saving = false;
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
