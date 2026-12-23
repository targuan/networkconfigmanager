import { Component, CUSTOM_ELEMENTS_SCHEMA, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { ApiService } from '../../services/api.service';
import { DashboardStats } from '../../models/api.models';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule, RouterLink, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="page-header">
      <div>
        <h1>Vue d'ensemble</h1>
        <p class="subtitle">Supervision des équipements réseau, configlets, tâches et Change Controls</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline btn-sm" (click)="load()">
          <cds-icon shape="refresh"></cds-icon> Actualiser
        </button>
        <a routerLink="/devices" class="btn btn-primary btn-sm">
          <cds-icon shape="switch"></cds-icon> Gérer les équipements
        </a>
      </div>
    </div>

    @if (loading) {
      <div class="empty-state">
        <span class="spinner spinner-inline"></span> Chargement des indicateurs...
      </div>
    } @else if (stats) {
      <div class="kpi-grid">
        <div class="kpi-card" (click)="go('/devices')">
          <span class="kpi-label">Équipements</span>
          <span class="kpi-value">{{ stats.totals.devices }}</span>
          <span class="kpi-foot">{{ stats.totals.in_sync_devices }} conforme(s)</span>
        </div>
        <div class="kpi-card" (click)="go('/devices')">
          <span class="kpi-label">Dérives détectées</span>
          <span class="kpi-value" [class.warning]="stats.totals.out_of_sync_devices > 0" [class.success]="stats.totals.out_of_sync_devices === 0">
            {{ stats.totals.out_of_sync_devices }}
          </span>
          <span class="kpi-foot">Running ≠ Configlet</span>
        </div>
        <div class="kpi-card" (click)="go('/configlets')">
          <span class="kpi-label">Configlets</span>
          <span class="kpi-value info">{{ stats.totals.configlets }}</span>
          <span class="kpi-foot">EOS · IOS · IOS XE</span>
        </div>
        <div class="kpi-card" (click)="go('/tasks')">
          <span class="kpi-label">Tâches en attente</span>
          <span class="kpi-value" [class.warning]="stats.totals.pending_tasks > 0">{{ stats.totals.pending_tasks }}</span>
          <span class="kpi-foot">Prêtes à grouper en CC</span>
        </div>
        <div class="kpi-card" (click)="go('/change-controls')">
          <span class="kpi-label">CC à approuver</span>
          <span class="kpi-value" [class.danger]="stats.totals.pending_approval_ccs > 0">{{ stats.totals.pending_approval_ccs }}</span>
          <span class="kpi-foot">Revue des diffs requise</span>
        </div>
        <div class="kpi-card" (click)="go('/change-controls')">
          <span class="kpi-label">CC approuvés</span>
          <span class="kpi-value success">{{ stats.totals.approved_ccs }}</span>
          <span class="kpi-foot">Prêts à exécuter</span>
        </div>
      </div>

      <div class="clr-row">
        <div class="clr-col-lg-4 clr-col-12">
          <div class="card">
            <div class="card-header">Répartition par plateforme</div>
            <div class="card-block">
              @for (item of platformRows; track item.key) {
                <div class="mb-2">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.25rem;">
                    <span class="platform-chip" [ngClass]="'platform-' + item.key">{{ item.label }}</span>
                    <strong class="small">{{ item.count }} équipement(s)</strong>
                  </div>
                  <div class="progress">
                    <progress [value]="item.pct" max="100"></progress>
                  </div>
                </div>
              }
            </div>
          </div>
        </div>

        <div class="clr-col-lg-8 clr-col-12">
          <div class="card">
            <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;">
              <span>Change Controls récents</span>
              <a routerLink="/change-controls" class="small">Voir tout →</a>
            </div>
            <div class="card-block" style="padding:0;">
              @if (stats.recent_change_controls.length === 0) {
                <div style="padding:1rem;" class="muted small">Aucun Change Control pour le moment.</div>
              } @else {
                <table class="table" style="margin:0;">
                  <thead>
                    <tr>
                      <th class="left">ID</th>
                      <th class="left">Titre</th>
                      <th class="left">Tâches</th>
                      <th class="left">Statut</th>
                      <th class="left">Créé par</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (cc of stats.recent_change_controls; track cc.id) {
                      <tr style="cursor:pointer;" (click)="go('/change-controls/' + cc.id)">
                        <td class="left"><strong>CC-{{ cc.id }}</strong></td>
                        <td class="left">{{ cc.title }}</td>
                        <td class="left">{{ cc.task_count }}</td>
                        <td class="left">
                          <span class="label" [ngClass]="ccStatusClass(cc.status)" style="margin:0;">{{ cc.status_display }}</span>
                        </td>
                        <td class="left muted">{{ cc.created_by_username }}</td>
                      </tr>
                    }
                  </tbody>
                </table>
              }
            </div>
          </div>
        </div>
      </div>

      <div class="card mt-2">
        <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;">
          <span>Dernières tâches générées</span>
          <a routerLink="/tasks" class="small">Voir toutes les tâches →</a>
        </div>
        <div class="card-block" style="padding:0;">
          @if (stats.recent_tasks.length === 0) {
            <div style="padding:1rem;" class="muted small">Aucune tâche générée pour le moment.</div>
          } @else {
            <table class="table" style="margin:0;">
              <thead>
                <tr>
                  <th class="left">Tâche</th>
                  <th class="left">Équipement</th>
                  <th class="left">Plateforme</th>
                  <th class="left">Configlet</th>
                  <th class="left">Diff</th>
                  <th class="left">Statut</th>
                </tr>
              </thead>
              <tbody>
                @for (t of stats.recent_tasks; track t.id) {
                  <tr>
                    <td class="left"><strong>#{{ t.id }}</strong></td>
                    <td class="left">{{ t.device_hostname }}</td>
                    <td class="left"><span class="platform-chip" [ngClass]="'platform-' + t.device_platform">{{ t.device_platform_display }}</span></td>
                    <td class="left">{{ t.configlet_name || '—' }} @if (t.configlet_version) { <span class="muted small">v{{ t.configlet_version }}</span> }</td>
                    <td class="left">
                      <span class="diff-stat-add">+{{ t.diff_stats.added || 0 }}</span>
                      /
                      <span class="diff-stat-del">-{{ t.diff_stats.removed || 0 }}</span>
                    </td>
                    <td class="left">
                      <span class="label" [ngClass]="taskStatusClass(t.status)" style="margin:0;">{{ t.status_display }}</span>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          }
        </div>
      </div>
    }
  `,
})
export class DashboardComponent implements OnInit {
  stats: DashboardStats | null = null;
  loading = true;

  constructor(private api: ApiService, private router: Router) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.getDashboardStats().subscribe({
      next: (data) => {
        this.stats = data;
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
  }

  get platformRows(): { key: string; label: string; count: number; pct: number }[] {
    if (!this.stats) return [];
    const total = this.stats.totals.devices || 1;
    const defs = [
      { key: 'eos', label: 'Arista EOS' },
      { key: 'iosxe', label: 'Cisco IOS XE' },
      { key: 'ios', label: 'Cisco IOS' },
    ];
    return defs.map((d) => {
      const count = this.stats?.devices_by_platform[d.key] || 0;
      return { ...d, count, pct: Math.round((count / total) * 100) };
    });
  }

  go(path: string): void {
    this.router.navigateByUrl(path);
  }

  ccStatusClass(status: string): string {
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
