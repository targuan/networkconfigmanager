import { Component, CUSTOM_ELEMENTS_SCHEMA, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { Subscription } from 'rxjs';
import { ApiService } from '../../services/api.service';
import { AuthService } from '../../services/auth.service';
import { ToastService } from '../../services/toast.service';
import { WebSocketService, WsEvent } from '../../services/websocket.service';
import { ChangeControlDetail, TaskSummary } from '../../models/api.models';
import { DiffViewerComponent } from '../../components/diff-viewer/diff-viewer.component';

@Component({
  selector: 'app-change-control-detail',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ClarityModule, DiffViewerComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="mb-1">
      <a routerLink="/change-controls" class="small">← Retour aux Change Controls</a>
    </div>

    @if (loading) {
      <div class="empty-state">
        <span class="spinner spinner-inline"></span> Chargement du Change Control...
      </div>
    } @else if (cc) {
      <div class="page-header">
        <div>
          <div class="flex-row">
            <h1 style="margin:0;">CC-{{ cc.id }} — {{ cc.title }}</h1>
            <span class="label" [ngClass]="statusClass(cc.status)" style="margin:0;">{{ cc.status_display }}</span>
            @if (wsConnected) {
              <span class="label label-success" style="margin:0;" title="Flux WebSocket connecté">Temps réel</span>
            }
          </div>
          <p class="subtitle">
            {{ cc.description || 'Aucune description' }}
            · Créé par <strong>{{ cc.created_by_username }}</strong>
            @if (cc.reviewed_by_username) { · Revu par <strong>{{ cc.reviewed_by_username }}</strong> }
            @if (cc.executed_by_username) { · Exécuté par <strong>{{ cc.executed_by_username }}</strong> }
          </p>
        </div>
        <div class="page-actions">
          <button class="btn btn-outline btn-sm" (click)="load()">
            <cds-icon shape="refresh"></cds-icon> Actualiser
          </button>
          @if (cc.status === 'draft' && canEdit) {
            <button class="btn btn-outline btn-sm" (click)="openAddTasksModal()">
              <cds-icon shape="plus"></cds-icon> Ajouter des tâches
            </button>
            <button class="btn btn-primary btn-sm" (click)="submitForApproval()" [disabled]="actionBusy || cc.tasks.length === 0">
              Soumettre pour approbation
            </button>
          }
          @if (cc.status === 'approved' && canApprove) {
            <button class="btn btn-success btn-sm" (click)="execute()" [disabled]="actionBusy">
              <cds-icon shape="play"></cds-icon> {{ actionBusy ? 'Exécution...' : 'Exécuter le Change Control' }}
            </button>
          }
          @if (cc.status === 'draft' || cc.status === 'pending_approval' || cc.status === 'approved') {
            <button class="btn btn-danger-outline btn-sm" (click)="cancel()" [disabled]="actionBusy">
              Annuler
            </button>
          }
        </div>
      </div>

      <!-- Workflow Stepper -->
      <div class="cc-stepper">
        <div class="cc-step" [ngClass]="stepClass(1)">
          <span class="step-dot">1</span>
          <span>Brouillon ({{ cc.tasks.length }} tâche(s))</span>
        </div>
        <div class="cc-step" [ngClass]="stepClass(2)">
          <span class="step-dot">2</span>
          <span>Revue &amp; Approbation</span>
        </div>
        <div class="cc-step" [ngClass]="stepClass(3)">
          <span class="step-dot">3</span>
          <span>Approuvé</span>
        </div>
        <div class="cc-step" [ngClass]="stepClass(4)">
          <span class="step-dot">4</span>
          <span>Exécuté</span>
        </div>
      </div>

      <!-- Approval / Review Panel -->
      @if (cc.status === 'pending_approval') {
        <div class="card mb-2" style="border-color:#f59e0b;background:#fffbeb;">
          <div class="card-header" style="background:#fef3c7;color:#92400e;font-weight:600;">
            Revue des diffs &amp; Décision d'approbation
          </div>
          <div class="card-block">
            @if (cc.can_approve) {
              <label style="display:flex;align-items:center;gap:0.5rem;font-size:0.82rem;font-weight:500;cursor:pointer;">
                <input type="checkbox" [(ngModel)]="diffsReviewed" />
                J'ai revu l'ensemble des diffs ci-dessous et valide leur application sur les équipements cibles.
              </label>
              <div class="mt-2">
                <label class="clr-control-label">Commentaire de revue (obligatoire en cas de rejet)</label>
                <textarea class="clr-textarea w-full" rows="2" [(ngModel)]="reviewComment" placeholder="Diffs vérifiés, fenêtre de changement validée..."></textarea>
              </div>
              <div class="flex-row mt-2">
                <button class="btn btn-success" (click)="approve()" [disabled]="!diffsReviewed || actionBusy">
                  <cds-icon shape="check-circle"></cds-icon> Approuver
                </button>
                <button class="btn btn-danger-outline" (click)="reject()" [disabled]="actionBusy">
                  <cds-icon shape="times-circle"></cds-icon> Rejeter
                </button>
              </div>
            } @else {
              <div class="small" style="color:#92400e;">
                @if (!canApprove) {
                  En attente de revue par un utilisateur ayant le rôle <strong>Approbateur</strong> ou <strong>Administrateur</strong>.
                } @else {
                  Séparation des tâches : vous ne pouvez pas approuver un Change Control que vous avez vous-même créé ou soumis.
                }
              </div>
            }
          </div>
        </div>
      }

      @if (cc.status === 'executing') {
        <clr-alert clrAlertType="info" [clrAlertClosable]="false" class="mb-2">
          <clr-alert-item>
            <span class="alert-text">
              <span class="spinner spinner-inline"></span>
              Exécution en cours par le worker Celery
              @if (cc.celery_task_id) { (job <code>{{ cc.celery_task_id }}</code>) }…
              La page se met à jour automatiquement.
            </span>
          </clr-alert-item>
        </clr-alert>
      }

      @if (cc.review_comment && (cc.status === 'approved' || cc.status === 'rejected' || cc.status === 'completed' || cc.status === 'completed_with_errors')) {
        <clr-alert [clrAlertType]="cc.status === 'rejected' ? 'danger' : 'success'" [clrAlertClosable]="false" class="mb-2">
          <clr-alert-item>
            <span class="alert-text">
              <strong>Commentaire de {{ cc.reviewed_by_username }} :</strong> {{ cc.review_comment }}
            </span>
          </clr-alert-item>
        </clr-alert>
      }

      <!-- Tasks & Diff Review -->
      <h2 style="font-size:1.05rem;font-weight:600;margin:1rem 0 0.75rem;">
        Tâches &amp; diffs associés ({{ cc.tasks.length }})
      </h2>

      @if (cc.tasks.length === 0) {
        <div class="empty-state">Aucune tâche dans ce Change Control.</div>
      } @else {
        @for (t of cc.tasks; track t.id) {
          <div class="card mb-2">
            <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;gap:0.75rem;flex-wrap:wrap;">
              <div class="flex-row">
                <strong>Tâche #{{ t.id }} — {{ t.device_hostname }}</strong>
                <span class="platform-chip" [ngClass]="'platform-' + t.device_platform">{{ t.device_platform_display }}</span>
                <span class="label" [ngClass]="taskStatusClass(t.status)" style="margin:0;">{{ t.status_display }}</span>
                <span class="muted small">{{ t.description }}</span>
              </div>
              <div class="flex-row">
                <span class="diff-stat-add">+{{ t.diff_stats.added || 0 }}</span>
                <span class="diff-stat-del">-{{ t.diff_stats.removed || 0 }}</span>
                @if (cc.status === 'draft' && canEdit) {
                  <button class="btn btn-sm btn-link" style="color:#991b1b;" (click)="removeTask(t.id)">Retirer</button>
                }
              </div>
            </div>
            <div class="card-block">
              <app-diff-viewer
                [title]="t.configlet_name ? t.configlet_name + ' (v' + t.configlet_version + ')' : t.action_display"
                [unifiedDiff]="t.diff_unified"
                [rows]="t.diff_rows"
                [stats]="t.diff_stats"
              ></app-diff-viewer>

              @if (t.error_message) {
                <clr-alert clrAlertType="danger" [clrAlertClosable]="false" class="mt-2">
                  <clr-alert-item><span class="alert-text">{{ t.error_message }}</span></clr-alert-item>
                </clr-alert>
              }

              @if (t.execution_log) {
                <div class="mt-2">
                  <div class="small muted mb-1">Journal d'exécution :</div>
                  <pre class="mono-log">{{ t.execution_log }}</pre>
                </div>
              }
            </div>
          </div>
        }
      }

      <!-- Audit Timeline -->
      <div class="card mt-2">
        <div class="card-header">Journal d'audit</div>
        <div class="card-block">
          <ul class="timeline-list">
            @for (ev of cc.events; track ev.id) {
              <li class="timeline-item">
                <span class="timeline-time">{{ ev.created_at | date:'dd/MM HH:mm:ss' }}</span>
                <span style="flex:1;">
                  <strong>{{ ev.actor_username }}</strong> — {{ ev.message }}
                </span>
              </li>
            }
          </ul>
        </div>
      </div>
    }

    <!-- Add Tasks Modal -->
    <clr-modal [(clrModalOpen)]="addModalOpen" [clrModalSize]="'lg'">
      <h3 class="modal-title">Ajouter des tâches en attente</h3>
      <div class="modal-body">
        @if (availableTasks.length === 0) {
          <div class="muted small">Aucune tâche en attente disponible.</div>
        } @else {
          <div style="border:1px solid #d2dce3;border-radius:4px;max-height:260px;overflow:auto;">
            @for (t of availableTasks; track t.id) {
              <label style="display:flex;align-items:center;gap:0.65rem;padding:0.55rem 0.75rem;border-bottom:1px solid #eef2f5;cursor:pointer;margin:0;">
                <input type="checkbox" [checked]="toAddIds.has(t.id)" (change)="toggleAdd(t.id)" />
                <span style="flex:1;">
                  <strong>#{{ t.id }} {{ t.device_hostname }}</strong>
                  <span class="muted small"> — {{ t.description }}</span>
                </span>
                <span class="diff-stat-add">+{{ t.diff_stats.added || 0 }}</span>
                <span class="diff-stat-del">-{{ t.diff_stats.removed || 0 }}</span>
              </label>
            }
          </div>
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" (click)="addModalOpen = false">Annuler</button>
        <button type="button" class="btn btn-primary" (click)="confirmAddTasks()" [disabled]="toAddIds.size === 0">
          Ajouter ({{ toAddIds.size }})
        </button>
      </div>
    </clr-modal>
  `,
})
export class ChangeControlDetailComponent implements OnInit, OnDestroy {
  ccId = 0;
  cc: ChangeControlDetail | null = null;
  loading = true;
  actionBusy = false;
  wsConnected = false;
  private wsSub: Subscription | null = null;

  diffsReviewed = false;
  reviewComment = '';

  addModalOpen = false;
  availableTasks: TaskSummary[] = [];
  toAddIds = new Set<number>();

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService,
    private ws: WebSocketService
  ) {}

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get canApprove(): boolean {
    return Boolean(this.auth.currentUser?.can_approve_cc);
  }

  ngOnInit(): void {
    this.route.paramMap.subscribe((params) => {
      this.disconnectWs();
      this.ccId = Number(params.get('id'));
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

    if (event.type === 'cc_status' || event.type === 'cc_finished') {
      if (event.change_control_id !== this.cc.id) return;
      this.cc.status = event.status;
      this.cc.status_display = event.status_display;
      if (event.celery_task_id) {
        this.cc.celery_task_id = event.celery_task_id;
      }
      if (event.type === 'cc_finished') {
        if (event.status === 'completed') {
          this.toast.success('Change Control exécuté avec succès sur tous les équipements !');
        } else if (event.status === 'completed_with_errors') {
          this.toast.error('Exécution terminée avec des erreurs. Consultez les logs ci-dessous.');
        }
        // Reload full detail once at the end to sync audit timeline and final diff stats.
        this.load();
      }
      return;
    }

    if (event.type !== 'task_status' && event.type !== 'task_log') return;

    const task = this.cc.tasks.find((t) => t.id === event.task_id);
    if (!task) return;

    if (event.type === 'task_status') {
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
    } else if (event.type === 'task_log') {
      task.execution_log = event.execution_log
        ? event.execution_log
        : `${task.execution_log || ''}\n${event.log_chunk}`.trim();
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
        this.toast.error('Change Control introuvable.');
        this.router.navigate(['/change-controls']);
      },
    });
  }

  stepClass(step: number): string {
    if (!this.cc) return '';
    const s = this.cc.status;
    if (s === 'rejected' || s === 'cancelled') {
      return step === 1 ? 'done' : step === 2 ? 'error' : '';
    }
    if (s === 'completed_with_errors') {
      return step < 4 ? 'done' : 'error';
    }
    const map: Record<string, number> = {
      draft: 1,
      pending_approval: 2,
      approved: 3,
      executing: 4,
      completed: 5,
    };
    const current = map[s] || 1;
    if (step < current) return 'done';
    if (step === current) return 'active';
    return '';
  }

  openAddTasksModal(): void {
    this.toAddIds.clear();
    this.addModalOpen = true;
    this.api.getTasks({ unassigned: '1' }).subscribe({
      next: (list) => (this.availableTasks = list),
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
        this.toast.success('Tâche(s) ajoutée(s).');
      },
      error: (err) => this.toast.error(err?.error?.detail || 'Erreur lors de l\'ajout.'),
    });
  }

  removeTask(taskId: number): void {
    this.api.removeTaskFromCC(this.ccId, taskId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.toast.success(`Tâche #${taskId} retirée et remise en attente.`);
      },
      error: (err) => this.toast.error(err?.error?.detail || 'Erreur.'),
    });
  }

  submitForApproval(): void {
    this.actionBusy = true;
    this.api.submitCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.success('Change Control soumis pour revue des diffs et approbation.');
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de la soumission.');
      },
    });
  }

  approve(): void {
    this.actionBusy = true;
    this.api.approveCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.success('Change Control approuvé ! Prêt à être exécuté.');
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de l\'approbation.');
      },
    });
  }

  reject(): void {
    if (!this.reviewComment.trim()) {
      this.toast.error('Veuillez indiquer un motif de rejet.');
      return;
    }
    this.actionBusy = true;
    this.api.rejectCC(this.ccId, this.reviewComment).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.show('Change Control rejeté. Les tâches ont été remises en attente.', 'warning');
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || 'Erreur lors du rejet.');
      },
    });
  }

  execute(): void {
    if (!confirm('Confirmer l\'exécution de ce Change Control sur les équipements cibles ?')) return;
    this.actionBusy = true;
    this.api.executeCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        if (updated.status === 'executing') {
          this.toast.show('Exécution mise en file Celery. Suivi temps réel WebSocket activé.', 'info');
          if (!this.wsConnected) {
            this.connectWs();
          }
        } else if (updated.status === 'completed') {
          this.toast.success('Change Control exécuté avec succès sur tous les équipements !');
        } else {
          this.toast.error('Exécution terminée avec des erreurs. Consultez les logs ci-dessous.');
        }
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de l\'exécution.');
      },
    });
  }

  cancel(): void {
    if (!confirm('Annuler ce Change Control et libérer ses tâches ?')) return;
    this.actionBusy = true;
    this.api.cancelCC(this.ccId).subscribe({
      next: (updated) => {
        this.cc = updated;
        this.actionBusy = false;
        this.toast.show('Change Control annulé.', 'info');
      },
      error: (err) => {
        this.actionBusy = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de l\'annulation.');
      },
    });
  }

  statusClass(status: string): string {
    switch (status) {
      case 'approved':
      case 'completed':
        return 'label-success';
      case 'pending_approval':
      case 'executing':
        return 'label-warning';
      case 'rejected':
      case 'completed_with_errors':
        return 'label-danger';
      default:
        return 'label-info';
    }
  }

  taskStatusClass(status: string): string {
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
