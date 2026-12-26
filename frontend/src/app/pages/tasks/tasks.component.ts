import { Component, CUSTOM_ELEMENTS_SCHEMA, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { Subscription } from 'rxjs';
import { ApiService } from '../../services/api.service';
import { AuthService } from '../../services/auth.service';
import { ToastService } from '../../services/toast.service';
import { WebSocketService, WsEvent } from '../../services/websocket.service';
import { TaskDetail, TaskSummary } from '../../models/api.models';
import { DiffViewerComponent } from '../../components/diff-viewer/diff-viewer.component';

@Component({
  selector: 'app-tasks',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ClarityModule, DiffViewerComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="page-header">
      <div>
        <h1>Tâches &amp; Diffs</h1>
        <p class="subtitle">Tâches générées lors de l'association ou la mise à jour d'un configlet — regroupez-les dans un Change Control</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline btn-sm" (click)="load()">
          <cds-icon shape="refresh"></cds-icon> Actualiser
        </button>
        @if (canEdit && selectedPendingIds.length > 0) {
          <button class="btn btn-primary btn-sm" (click)="openCreateCCModal()">
            <cds-icon shape="shield-check"></cds-icon> Créer un Change Control ({{ selectedPendingIds.length }})
          </button>
        }
      </div>
    </div>

    <div class="flex-row mb-2">
      @for (f of statusFilters; track f.value) {
        <button
          type="button"
          class="btn btn-sm"
          [class.btn-primary]="filterStatus === f.value"
          [class.btn-outline]="filterStatus !== f.value"
          (click)="setFilter(f.value)"
        >
          {{ f.label }}
        </button>
      }
    </div>

    <clr-datagrid [clrDgLoading]="loading" [(clrDgSelected)]="selectedTasks">
      <clr-dg-column>ID</clr-dg-column>
      <clr-dg-column>Équipement</clr-dg-column>
      <clr-dg-column>Configlet / Action</clr-dg-column>
      <clr-dg-column>Diff</clr-dg-column>
      <clr-dg-column>Statut</clr-dg-column>
      <clr-dg-column>Change Control</clr-dg-column>
      <clr-dg-column>Créée le</clr-dg-column>
      <clr-dg-column>Actions</clr-dg-column>

      <clr-dg-row *clrDgItems="let t of tasks" [clrDgItem]="t" [clrDgSelectable]="t.status === 'pending'">
        <clr-dg-cell><strong>#{{ t.id }}</strong></clr-dg-cell>
        <clr-dg-cell>
          <strong>{{ t.device_hostname }}</strong>
          <div><span class="platform-chip" [ngClass]="'platform-' + t.device_platform">{{ t.device_platform_display }}</span></div>
        </clr-dg-cell>
        <clr-dg-cell>
          <div>{{ t.description }}</div>
          <div class="muted small">{{ t.action_display }}</div>
        </clr-dg-cell>
        <clr-dg-cell>
          <span class="diff-stat-add">+{{ t.diff_stats.added || 0 }}</span>
          /
          <span class="diff-stat-del">-{{ t.diff_stats.removed || 0 }}</span>
        </clr-dg-cell>
        <clr-dg-cell>
          <span class="label" [ngClass]="statusBadgeClass(t.status)" style="margin:0;">{{ t.status_display }}</span>
        </clr-dg-cell>
        <clr-dg-cell>
          @if (t.change_control) {
            <a [routerLink]="['/change-controls', t.change_control]">CC-{{ t.change_control }}</a>
          } @else {
            <span class="muted small">—</span>
          }
        </clr-dg-cell>
        <clr-dg-cell class="small muted">{{ t.created_at | date:'dd/MM HH:mm' }}</clr-dg-cell>
        <clr-dg-cell>
          <button class="btn btn-sm btn-outline" (click)="openDetail(t)">
            Voir diff
          </button>
        </clr-dg-cell>
      </clr-dg-row>

      <clr-dg-footer>{{ tasks.length }} tâche(s)</clr-dg-footer>
    </clr-datagrid>

    <!-- Task Detail + Diff Modal -->
    <clr-modal [(clrModalOpen)]="detailModalOpen" [clrModalSize]="'xl'">
      <h3 class="modal-title">
        Tâche #{{ activeTask?.id }} — {{ activeTask?.device_hostname }}
      </h3>
      <div class="modal-body">
        @if (detailLoading) {
          <span class="spinner spinner-inline"></span> Chargement du diff...
        } @else if (activeTask) {
          <div class="flex-row mb-2" style="justify-content:space-between;">
            <div class="flex-row">
              <span class="label" [ngClass]="statusBadgeClass(activeTask.status)" style="margin:0;">{{ activeTask.status_display }}</span>
              <span class="platform-chip" [ngClass]="'platform-' + activeTask.device_platform">{{ activeTask.device_platform_display }}</span>
              <span class="small muted">{{ activeTask.description }}</span>
            </div>
            <div class="flex-row">
              @if (canEdit && (activeTask.status === 'pending' || activeTask.status === 'in_change_control')) {
                <button class="btn btn-sm btn-outline" (click)="refreshDiff(activeTask)">
                  <cds-icon shape="refresh"></cds-icon> Rafraîchir diff
                </button>
              }
              @if (canEdit && activeTask.status === 'pending') {
                <button class="btn btn-sm btn-danger-outline" (click)="cancelTask(activeTask)">
                  Annuler la tâche
                </button>
              }
              @if (canEdit && activeTask.status === 'completed') {
                <button class="btn btn-sm btn-warning-outline" (click)="createRollback(activeTask)">
                  <cds-icon shape="undo"></cds-icon> Créer rollback
                </button>
              }
            </div>
          </div>

          <app-diff-viewer
            [title]="'Diff ' + activeTask.device_hostname + (activeTask.configlet_name ? ' → ' + activeTask.configlet_name + ' v' + activeTask.configlet_version : '')"
            [unifiedDiff]="activeTask.diff_unified"
            [rows]="activeTask.diff_rows"
            [stats]="activeTask.diff_stats"
          ></app-diff-viewer>

          @if (activeTask.error_message) {
            <clr-alert clrAlertType="danger" [clrAlertClosable]="false" class="mt-2">
              <clr-alert-item><span class="alert-text">{{ activeTask.error_message }}</span></clr-alert-item>
            </clr-alert>
          }

          @if (activeTask.execution_log) {
            <div class="mt-2">
              <div class="small muted mb-1">Journal d'exécution :</div>
              <pre class="mono-log">{{ activeTask.execution_log }}</pre>
            </div>
          }
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-primary" (click)="detailModalOpen = false">Fermer</button>
      </div>
    </clr-modal>

    <!-- Create Change Control Modal -->
    <clr-modal [(clrModalOpen)]="ccModalOpen" [clrModalSize]="'md'">
      <h3 class="modal-title">Nouveau Change Control</h3>
      <div class="modal-body">
        <p class="small muted">{{ selectedPendingIds.length }} tâche(s) sélectionnée(s) : {{ selectedPendingIds.join(', ') }}</p>
        <div>
          <label class="clr-control-label">Titre *</label>
          <input class="clr-input w-full" [(ngModel)]="ccTitle" placeholder="Ex: Déploiement VLANs datacenter" />
        </div>
        <div class="mt-2">
          <label class="clr-control-label">Description</label>
          <textarea class="clr-textarea w-full" rows="3" [(ngModel)]="ccDescription" placeholder="Contexte, fenêtre de maintenance, plan de rollback..."></textarea>
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" (click)="ccModalOpen = false">Annuler</button>
        <button type="button" class="btn btn-primary" (click)="createCC()" [disabled]="savingCC">
          {{ savingCC ? 'Création...' : 'Créer le Change Control' }}
        </button>
      </div>
    </clr-modal>
  `,
})
export class TasksComponent implements OnInit, OnDestroy {
  tasks: TaskSummary[] = [];
  selectedTasks: TaskSummary[] = [];
  loading = true;
  filterStatus = '';
  private wsSub: Subscription | null = null;

  detailModalOpen = false;
  detailLoading = false;
  activeTask: TaskDetail | null = null;

  ccModalOpen = false;
  ccTitle = '';
  ccDescription = '';
  savingCC = false;

  statusFilters = [
    { value: '', label: 'Toutes' },
    { value: 'pending', label: 'En attente' },
    { value: 'in_change_control', label: 'Dans un CC' },
    { value: 'approved', label: 'Approuvées' },
    { value: 'running', label: 'En cours' },
    { value: 'completed', label: 'Terminées' },
    { value: 'failed', label: 'Échouées' },
    { value: 'superseded', label: 'Remplacées' },
  ];

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService,
    private router: Router,
    private ws: WebSocketService
  ) {}

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get selectedPendingIds(): number[] {
    return this.selectedTasks.filter((t) => t.status === 'pending').map((t) => t.id);
  }

  ngOnInit(): void {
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
    if (event.type !== 'task_status' && event.type !== 'task_log') return;

    const row = this.tasks.find((t) => t.id === event.task_id);
    if (row && event.type === 'task_status') {
      row.status = event.status;
      row.status_display = event.status_display;
      if (event.executed_at) row.executed_at = event.executed_at;
      if (event.diff_stats) row.diff_stats = event.diff_stats;
    }

    if (this.activeTask && this.activeTask.id === event.task_id) {
      if (event.type === 'task_status') {
        this.activeTask.status = event.status;
        this.activeTask.status_display = event.status_display;
        this.activeTask.error_message = event.error_message;
        if (event.execution_log) this.activeTask.execution_log = event.execution_log;
        if (event.executed_at) this.activeTask.executed_at = event.executed_at;
      } else if (event.type === 'task_log') {
        this.activeTask.execution_log = event.execution_log
          ? event.execution_log
          : `${this.activeTask.execution_log || ''}\n${event.log_chunk}`.trim();
      }
    }
  }

  setFilter(status: string): void {
    this.filterStatus = status;
    this.selectedTasks = [];
    this.load();
  }

  load(): void {
    this.loading = true;
    const filters: Record<string, string> = {};
    if (this.filterStatus) filters['status'] = this.filterStatus;
    this.api.getTasks(filters).subscribe({
      next: (list) => {
        this.tasks = list;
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
        this.toast.error('Impossible de charger le détail de la tâche.');
      },
    });
  }

  refreshDiff(t: TaskDetail): void {
    this.api.refreshTaskDiff(t.id).subscribe({
      next: (updated) => {
        this.activeTask = updated;
        this.toast.success('Diff recalculé depuis la configuration active.');
        this.load();
      },
      error: (err) => this.toast.error(err?.error?.detail || 'Erreur lors du rafraîchissement.'),
    });
  }

  cancelTask(t: TaskDetail): void {
    if (!confirm(`Annuler la tâche #${t.id} ?`)) return;
    this.api.cancelTask(t.id).subscribe({
      next: (updated) => {
        this.activeTask = updated;
        this.toast.success('Tâche annulée.');
        this.load();
      },
      error: (err) => this.toast.error(err?.error?.detail || 'Impossible d\'annuler.'),
    });
  }

  createRollback(t: TaskDetail): void {
    this.api.rollbackTask(t.id).subscribe({
      next: (rb) => {
        this.toast.success(`Tâche de rollback #${rb.id} créée pour ${rb.device_hostname}.`);
        this.detailModalOpen = false;
        this.load();
      },
      error: (err) => this.toast.error(err?.error?.detail || 'Erreur lors de la création du rollback.'),
    });
  }

  openCreateCCModal(): void {
    this.ccTitle = '';
    this.ccDescription = '';
    this.ccModalOpen = true;
  }

  createCC(): void {
    if (!this.ccTitle.trim()) {
      this.toast.error('Le titre du Change Control est requis.');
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
          this.router.navigate(['/change-controls', cc.id]);
        },
        error: (err) => {
          this.savingCC = false;
          this.toast.error(err?.error?.detail || 'Erreur lors de la création.');
        },
      });
  }

  statusBadgeClass(status: string): string {
    switch (status) {
      case 'completed':
      case 'approved':
        return 'label-success';
      case 'pending':
      case 'running':
        return 'label-warning';
      case 'failed':
        return 'label-danger';
      case 'in_change_control':
        return 'label-info';
      default:
        return '';
    }
  }
}
