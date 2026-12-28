import {
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import { ChangeControlSummary, TaskSummary } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-change-controls",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, PaginationComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./change-controls.component.html",
})
export class ChangeControlsComponent implements OnInit {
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
    { value: "", label: "Tous" },
    { value: "draft", label: "Brouillons" },
    { value: "pending_approval", label: "En attente d'approbation" },
    { value: "approved", label: "Approuvés" },
    { value: "completed", label: "Exécutés" },
    { value: "completed_with_errors", label: "Avec erreurs" },
    { value: "rejected", label: "Rejetés" },
  ];

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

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
          this.items = res.results;
          this.totalCount = res.count;
          this.hasNext = Boolean(res.next);
          this.hasPrevious = Boolean(res.previous);
          this.loading = false;
        },
        error: () => (this.loading = false),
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
      next: (res) => (this.pendingTasks = res.results),
    });
  }

  toggleTask(id: number): void {
    if (this.selectedTaskIds.has(id)) this.selectedTaskIds.delete(id);
    else this.selectedTaskIds.add(id);
  }

  create(): void {
    if (!this.title.trim()) {
      this.toast.error("Le titre est requis.");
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
          this.saving = false;
          this.createOpen = false;
          this.toast.success(`Change Control CC-${cc.id} créé.`);
          this.router.navigate(["/change-controls", cc.id]);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(err?.error?.detail || "Erreur lors de la création.");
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
