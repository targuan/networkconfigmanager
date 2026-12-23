import { Component, CUSTOM_ELEMENTS_SCHEMA, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { ApiService } from '../../services/api.service';
import { AuthService } from '../../services/auth.service';
import { ToastService } from '../../services/toast.service';
import { ChangeControlSummary, TaskSummary } from '../../models/api.models';

@Component({
  selector: 'app-change-controls',
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="page-header">
      <div>
        <h1>Change Controls</h1>
        <p class="subtitle">Regroupement des tâches, revue obligatoire des diffs, approbation et exécution contrôlée</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline btn-sm" (click)="load()">
          <cds-icon shape="refresh"></cds-icon> Actualiser
        </button>
        @if (canEdit) {
          <button class="btn btn-primary btn-sm" (click)="openCreateModal()">
            <cds-icon shape="plus"></cds-icon> Nouveau Change Control
          </button>
        }
      </div>
    </div>

    <div class="flex-row mb-2">
      @for (f of filters; track f.value) {
        <button
          type="button"
          class="btn btn-sm"
          [class.btn-primary]="filterStatus === f.value"
          [class.btn-outline]="filterStatus !== f.value"
          (click)="filterStatus = f.value; load()"
        >
          {{ f.label }}
        </button>
      }
    </div>

    <clr-datagrid [clrDgLoading]="loading">
      <clr-dg-column>ID</clr-dg-column>
      <clr-dg-column>Titre</clr-dg-column>
      <clr-dg-column>Équipements</clr-dg-column>
      <clr-dg-column>Tâches</clr-dg-column>
      <clr-dg-column>Statut</clr-dg-column>
      <clr-dg-column>Créé / Approuvé par</clr-dg-column>
      <clr-dg-column>Action</clr-dg-column>

      <clr-dg-row *clrDgItems="let cc of items">
        <clr-dg-cell><strong>CC-{{ cc.id }}</strong></clr-dg-cell>
        <clr-dg-cell>
          <strong>{{ cc.title }}</strong>
          @if (cc.description) {
            <div class="muted small">{{ cc.description | slice:0:80 }}{{ cc.description.length > 80 ? '…' : '' }}</div>
          }
        </clr-dg-cell>
        <clr-dg-cell>
          @if (cc.devices_summary.length > 0) {
            <div class="flex-row" style="gap:0.25rem;">
              @for (h of cc.devices_summary; track h) {
                <span class="label" style="margin:0;">{{ h }}</span>
              }
            </div>
          } @else {
            <span class="muted small">—</span>
          }
        </clr-dg-cell>
        <clr-dg-cell>{{ cc.task_count }}</clr-dg-cell>
        <clr-dg-cell>
          <span class="label" [ngClass]="statusClass(cc.status)" style="margin:0;">{{ cc.status_display }}</span>
        </clr-dg-cell>
        <clr-dg-cell class="small">
          <div>Créé : {{ cc.created_by_username || '—' }}</div>
          @if (cc.reviewed_by_username) {
            <div class="muted">Revu : {{ cc.reviewed_by_username }}</div>
          }
        </clr-dg-cell>
        <clr-dg-cell>
          <button class="btn btn-sm btn-primary" (click)="openDetail(cc.id)">
            {{ cc.status === 'pending_approval' ? 'Revoir les diffs' : 'Ouvrir' }}
          </button>
        </clr-dg-cell>
      </clr-dg-row>

      <clr-dg-footer>{{ items.length }} Change Control(s)</clr-dg-footer>
    </clr-datagrid>

    <!-- Create Modal -->
    <clr-modal [(clrModalOpen)]="createOpen" [clrModalSize]="'lg'">
      <h3 class="modal-title">Créer un Change Control</h3>
      <div class="modal-body">
        <div>
          <label class="clr-control-label">Titre *</label>
          <input class="clr-input w-full" [(ngModel)]="title" placeholder="Ex: Fenêtre de maintenance datacenter PAR-DC1" />
        </div>
        <div class="mt-2">
          <label class="clr-control-label">Description / Plan d'intervention</label>
          <textarea class="clr-textarea w-full" rows="2" [(ngModel)]="description"></textarea>
        </div>

        <div class="mt-2">
          <label class="clr-control-label">Tâches en attente à inclure</label>
          @if (pendingTasks.length === 0) {
            <div class="muted small mt-1">Aucune tâche en attente disponible. Vous pouvez créer le brouillon et en ajouter plus tard.</div>
          } @else {
            <div style="border:1px solid #d2dce3;border-radius:4px;max-height:240px;overflow:auto;margin-top:0.35rem;">
              @for (t of pendingTasks; track t.id) {
                <label style="display:flex;align-items:center;gap:0.65rem;padding:0.55rem 0.75rem;border-bottom:1px solid #eef2f5;cursor:pointer;margin:0;">
                  <input type="checkbox" [checked]="selectedTaskIds.has(t.id)" (change)="toggleTask(t.id)" />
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
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" (click)="createOpen = false">Annuler</button>
        <button type="button" class="btn btn-primary" (click)="create()" [disabled]="saving">
          {{ saving ? 'Création...' : 'Créer' }}
        </button>
      </div>
    </clr-modal>
  `,
})
export class ChangeControlsComponent implements OnInit {
  items: ChangeControlSummary[] = [];
  pendingTasks: TaskSummary[] = [];
  loading = true;
  filterStatus = '';

  createOpen = false;
  title = '';
  description = '';
  selectedTaskIds = new Set<number>();
  saving = false;

  filters = [
    { value: '', label: 'Tous' },
    { value: 'draft', label: 'Brouillons' },
    { value: 'pending_approval', label: 'En attente d\'approbation' },
    { value: 'approved', label: 'Approuvés' },
    { value: 'completed', label: 'Exécutés' },
    { value: 'completed_with_errors', label: 'Avec erreurs' },
    { value: 'rejected', label: 'Rejetés' },
  ];

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService,
    private router: Router
  ) {}

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.getChangeControls(this.filterStatus || undefined).subscribe({
      next: (list) => {
        this.items = list;
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
  }

  openCreateModal(): void {
    this.title = '';
    this.description = '';
    this.selectedTaskIds.clear();
    this.createOpen = true;
    this.api.getTasks({ unassigned: '1' }).subscribe({
      next: (list) => (this.pendingTasks = list),
    });
  }

  toggleTask(id: number): void {
    if (this.selectedTaskIds.has(id)) this.selectedTaskIds.delete(id);
    else this.selectedTaskIds.add(id);
  }

  create(): void {
    if (!this.title.trim()) {
      this.toast.error('Le titre est requis.');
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
          this.router.navigate(['/change-controls', cc.id]);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(err?.error?.detail || 'Erreur lors de la création.');
        },
      });
  }

  openDetail(id: number): void {
    this.router.navigate(['/change-controls', id]);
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
}
