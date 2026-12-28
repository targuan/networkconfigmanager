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
import { ChangeControlDetail, TaskSummary } from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";

@Component({
  selector: "app-change-control-detail",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterLink,
    ClarityModule,
    DiffViewerComponent,
    BreadcrumbsComponent,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./change-control-detail.component.html",
})
export class ChangeControlDetailComponent implements OnInit, OnDestroy {
  ccId = 0;
  cc: ChangeControlDetail | null = null;
  loading = true;
  actionBusy = false;
  wsConnected = false;
  private wsSub: Subscription | null = null;

  diffsReviewed = false;
  reviewComment = "";

  addModalOpen = false;
  availableTasks: TaskSummary[] = [];
  toAddIds = new Set<number>();

  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private ws = inject(WebSocketService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get canApprove(): boolean {
    return Boolean(this.auth.currentUser?.can_approve_cc);
  }

  ngOnInit(): void {
    this.route.paramMap.subscribe((params) => {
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
    this.wsConnected = true;
    this.wsSub = this.ws.connectToChangeControl(this.ccId).subscribe({
      next: (event) => this.handleWsEvent(event),
      error: () => {
        this.wsConnected = false;
      },
      complete: () => {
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
    if (!this.cc) return;

    if (event.type === "cc_status" || event.type === "cc_finished") {
      if (event.change_control_id !== this.cc.id) return;
      this.cc.status = event.status;
      this.cc.status_display = event.status_display;
      if (event.celery_task_id) {
        this.cc.celery_task_id = event.celery_task_id;
      }
      if (event.type === "cc_finished") {
        if (event.status === "completed") {
          this.toast.success(
            "Change Control exécuté avec succès sur tous les équipements !",
          );
        } else if (event.status === "completed_with_errors") {
          this.toast.error(
            "Exécution terminée avec des erreurs. Consultez les logs ci-dessous.",
          );
        }
        // Reload full detail once at the end to sync audit timeline and final diff stats.
        this.load();
      }
      return;
    }

    if (event.type !== "task_status" && event.type !== "task_log") return;

    const task = this.cc.tasks.find((t) => t.id === event.task_id);
    if (!task) return;

    if (event.type === "task_status") {
      task.status = event.status;
      task.status_display = event.status_display;
      task.error_message = event.error_message;
      if (event.execution_log) {
        task.execution_log = event.execution_log;
      }
      if (event.executed_at) {
        task.executed_at = event.executed_at;
      }
      if (event.diff_stats) {
        task.diff_stats = event.diff_stats;
      }
    } else if (event.type === "task_log") {
      task.execution_log = event.execution_log
        ? event.execution_log
        : `${task.execution_log || ""}\n${event.log_chunk}`.trim();
    }
  }

  load(): void {
    this.loading = true;
    this.api.getChangeControl(this.ccId).subscribe({
      next: (data) => {
        this.cc = data;
        this.loading = false;
      },
      error: () => {
        this.loading = false;
        this.disconnectWs();
        this.toast.error("Change Control introuvable.");
        this.router.navigate(["/change-controls"]);
      },
    });
  }

  stepClass(step: number): string {
    if (!this.cc) return "";
    const s = this.cc.status;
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
    this.addModalOpen = true;
    this.api.getTasks({ unassigned: "1" }).subscribe({
      next: (res) => (this.availableTasks = res.results),
    });
  }

  toggleAdd(id: number): void {
    if (this.toAddIds.has(id)) this.toAddIds.delete(id);
    else this.toAddIds.add(id);
  }

  confirmAddTasks(): void {
    this.api.addTasksToCC(this.ccId, Array.from(this.toAddIds)).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.addModalOpen = false;
        this.toast.success("Tâche(s) ajoutée(s).");
      },
      error: (err) =>
        this.toast.error(err?.error?.detail || "Erreur lors de l'ajout."),
    });
  }

  removeTask(taskId: number): void {
    this.api.removeTaskFromCC(this.ccId, taskId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.toast.success(`Tâche #${taskId} retirée et remise en attente.`);
      },
      error: (err) => this.toast.error(err?.error?.detail || "Erreur."),
    });
  }

  submitForApproval(): void {
    this.actionBusy = true;
    this.api.submitCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.success(
          "Change Control soumis pour revue des diffs et approbation.",
        );
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || "Erreur lors de la soumission.");
      },
    });
  }

  approve(): void {
    this.actionBusy = true;
    this.api.approveCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.success("Change Control approuvé ! Prêt à être exécuté.");
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || "Erreur lors de l'approbation.");
      },
    });
  }

  reject(): void {
    if (!this.reviewComment.trim()) {
      this.toast.error("Veuillez indiquer un motif de rejet.");
      return;
    }
    this.actionBusy = true;
    this.api.rejectCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.show(
          "Change Control rejeté. Les tâches ont été remises en attente.",
          "warning",
        );
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || "Erreur lors du rejet.");
      },
    });
  }

  execute(): void {
    if (
      !confirm(
        "Confirmer l'exécution de ce Change Control sur les équipements cibles ?",
      )
    )
      return;
    this.actionBusy = true;
    this.api.executeCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        if (updated.status === "executing") {
          this.toast.show(
            "Exécution mise en file Celery. Suivi temps réel WebSocket activé.",
            "info",
          );
          if (!this.wsConnected) {
            this.connectWs();
          }
        } else if (updated.status === "completed") {
          this.toast.success(
            "Change Control exécuté avec succès sur tous les équipements !",
          );
        } else {
          this.toast.error(
            "Exécution terminée avec des erreurs. Consultez les logs ci-dessous.",
          );
        }
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || "Erreur lors de l'exécution.");
      },
    });
  }

  cancel(): void {
    if (!confirm("Annuler ce Change Control et libérer ses tâches ?")) return;
    this.actionBusy = true;
    this.api.cancelCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.show("Change Control annulé.", "info");
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || "Erreur lors de l'annulation.");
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
