import { Component, CUSTOM_ELEMENTS_SCHEMA, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { ApiService } from '../../services/api.service';
import { AuthService } from '../../services/auth.service';
import { ToastService } from '../../services/toast.service';
import {
  Configlet,
  ConnectionMode,
  Device,
  DeviceDiffResponse,
  Platform,
  Transport,
} from '../../models/api.models';
import { DiffViewerComponent } from '../../components/diff-viewer/diff-viewer.component';

@Component({
  selector: 'app-devices',
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, DiffViewerComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="page-header">
      <div>
        <h1>Équipements réseau</h1>
        <p class="subtitle">Inventaire Arista EOS, Cisco IOS et Cisco IOS XE — mode simulé ou connexion réelle (SSH / eAPI)</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline btn-sm" (click)="load()">
          <cds-icon shape="refresh"></cds-icon> Actualiser
        </button>
        @if (canEdit) {
          <button class="btn btn-primary btn-sm" (click)="openCreateModal()">
            <cds-icon shape="plus"></cds-icon> Ajouter un équipement
          </button>
        }
      </div>
    </div>

    <div class="flex-row mb-2">
      <input
        type="text"
        class="clr-input"
        style="max-width:260px;background:#fff;border:1px solid #cbd5e1;border-radius:3px;padding:0.3rem 0.6rem;"
        placeholder="Rechercher hostname, IP, site..."
        [(ngModel)]="search"
      />
      <select class="clr-select" [(ngModel)]="filterPlatform" style="background:#fff;border:1px solid #cbd5e1;border-radius:3px;padding:0.3rem 0.6rem;">
        <option value="">Toutes plateformes</option>
        <option value="eos">Arista EOS</option>
        <option value="iosxe">Cisco IOS XE</option>
        <option value="ios">Cisco IOS</option>
      </select>
      <select class="clr-select" [(ngModel)]="filterStatus" style="background:#fff;border:1px solid #cbd5e1;border-radius:3px;padding:0.3rem 0.6rem;">
        <option value="">Tous statuts</option>
        <option value="in_sync">Conforme</option>
        <option value="out_of_sync">Dérive détectée</option>
        <option value="unassigned">Sans configlet</option>
        <option value="unreachable">Injoignable</option>
      </select>
    </div>

    <clr-datagrid [clrDgLoading]="loading">
      <clr-dg-column>Hostname</clr-dg-column>
      <clr-dg-column>IP Mgmt</clr-dg-column>
      <clr-dg-column>Plateforme</clr-dg-column>
      <clr-dg-column>Mode / Transport</clr-dg-column>
      <clr-dg-column>Configlet associé</clr-dg-column>
      <clr-dg-column>Conformité</clr-dg-column>
      <clr-dg-column>Actions</clr-dg-column>

      <clr-dg-row *clrDgItems="let d of filteredDevices">
        <clr-dg-cell>
          <strong>{{ d.hostname }}</strong>
          @if (d.site) {
            <div class="muted small">{{ d.site }} {{ d.model ? '· ' + d.model : '' }}</div>
          }
        </clr-dg-cell>
        <clr-dg-cell><code>{{ d.management_ip }}</code></clr-dg-cell>
        <clr-dg-cell>
          <span class="platform-chip" [ngClass]="'platform-' + d.platform">{{ d.platform_display }}</span>
          @if (d.os_version) {
            <div class="muted small">{{ d.os_version }}</div>
          }
        </clr-dg-cell>
        <clr-dg-cell>
          <span class="label" [ngClass]="d.connection_mode === 'real' ? 'label-warning' : 'label-info'" style="margin:0;">
            {{ d.connection_mode_display }}
          </span>
          <div class="muted small">{{ d.transport_display }}</div>
        </clr-dg-cell>
        <clr-dg-cell>
          @if (d.configlet_name) {
            <span class="small"><strong>{{ d.configlet_name }}</strong> <span class="muted">v{{ d.configlet_version }}</span></span>
          } @else {
            <span class="muted small">Aucun</span>
          }
        </clr-dg-cell>
        <clr-dg-cell>
          <span class="label" [ngClass]="statusBadgeClass(d.status)" style="margin:0;">
            {{ d.status_display }}
          </span>
          @if (d.pending_tasks_count > 0) {
            <div class="small" style="color:#0072a3;margin-top:0.15rem;">
              {{ d.pending_tasks_count }} tâche(s) active(s)
            </div>
          }
        </clr-dg-cell>
        <clr-dg-cell>
          <div class="flex-row" style="gap:0.25rem;">
            @if (canEdit) {
              <button class="btn btn-sm btn-primary" (click)="openAssignModal(d)">
                Configlet
              </button>
            }
            <button class="btn btn-sm btn-outline" (click)="openDiffModal(d)">
              Diff
            </button>
            <clr-dropdown>
              <button type="button" class="btn btn-sm btn-link" clrDropdownTrigger>Plus</button>
              <clr-dropdown-menu *clrIfOpen clrPosition="bottom-right">
                <button type="button" clrDropdownItem (click)="testConnection(d)">Tester connexion</button>
                @if (canEdit) {
                  <button type="button" clrDropdownItem (click)="syncRunning(d)">Synchroniser running-config</button>
                  <button type="button" clrDropdownItem (click)="openEditModal(d)">Modifier</button>
                  <div class="dropdown-divider"></div>
                  <button type="button" clrDropdownItem (click)="deleteDevice(d)" style="color:#991b1b;">Supprimer</button>
                }
              </clr-dropdown-menu>
            </clr-dropdown>
          </div>
        </clr-dg-cell>
      </clr-dg-row>

      <clr-dg-footer>{{ filteredDevices.length }} équipement(s)</clr-dg-footer>
    </clr-datagrid>

    <!-- Create / Edit Device Modal -->
    <clr-modal [(clrModalOpen)]="deviceModalOpen" [clrModalSize]="'lg'">
      <h3 class="modal-title">{{ editingDevice ? 'Modifier ' + editingDevice.hostname : 'Nouvel équipement' }}</h3>
      <div class="modal-body">
        <div class="clr-row">
          <div class="clr-col-6">
            <label class="clr-control-label">Hostname *</label>
            <input class="clr-input w-full" [(ngModel)]="form.hostname" placeholder="PAR-DC1-LEAF02" />
          </div>
          <div class="clr-col-6">
            <label class="clr-control-label">Adresse IP de management *</label>
            <input class="clr-input w-full" [(ngModel)]="form.management_ip" placeholder="10.255.1.12" />
          </div>
        </div>

        <div class="clr-row mt-2">
          <div class="clr-col-4">
            <label class="clr-control-label">Plateforme *</label>
            <select class="clr-select w-full" [(ngModel)]="form.platform">
              <option value="eos">Arista EOS</option>
              <option value="iosxe">Cisco IOS XE</option>
              <option value="ios">Cisco IOS</option>
            </select>
          </div>
          <div class="clr-col-4">
            <label class="clr-control-label">Modèle</label>
            <input class="clr-input w-full" [(ngModel)]="form.model" placeholder="DCS-7050SX3 / C9300" />
          </div>
          <div class="clr-col-4">
            <label class="clr-control-label">Version OS</label>
            <input class="clr-input w-full" [(ngModel)]="form.os_version" placeholder="4.32.1F / 17.12.3a" />
          </div>
        </div>

        <div class="clr-row mt-2">
          <div class="clr-col-4">
            <label class="clr-control-label">Site / Localisation</label>
            <input class="clr-input w-full" [(ngModel)]="form.site" placeholder="Paris DC1" />
          </div>
          <div class="clr-col-4">
            <label class="clr-control-label">Mode de connexion</label>
            <select class="clr-select w-full" [(ngModel)]="form.connection_mode" (ngModelChange)="onModeChange($event)">
              <option value="simulated">Simulé (intégré)</option>
              <option value="real">Réel (réseau)</option>
            </select>
          </div>
          <div class="clr-col-4">
            <label class="clr-control-label">Transport</label>
            <select class="clr-select w-full" [(ngModel)]="form.transport">
              @if (form.connection_mode === 'simulated') {
                <option value="simulated">Simulateur intégré</option>
              } @else {
                <option value="ssh_netmiko">SSH (Netmiko)</option>
                @if (form.platform === 'eos') {
                  <option value="eapi">Arista eAPI (JSON-RPC)</option>
                }
              }
            </select>
          </div>
        </div>

        @if (form.connection_mode === 'real') {
          <div class="clr-row mt-2">
            <div class="clr-col-3">
              <label class="clr-control-label">Port SSH</label>
              <input class="clr-input w-full" type="number" [(ngModel)]="form.ssh_port" />
            </div>
            <div class="clr-col-3">
              <label class="clr-control-label">Port API</label>
              <input class="clr-input w-full" type="number" [(ngModel)]="form.api_port" />
            </div>
            <div class="clr-col-3">
              <label class="clr-control-label">Utilisateur</label>
              <input class="clr-input w-full" [(ngModel)]="form.username" placeholder="netops" />
            </div>
            <div class="clr-col-3">
              <label class="clr-control-label">Mot de passe</label>
              <input class="clr-input w-full" type="password" [(ngModel)]="form.password" placeholder="••••••" />
            </div>
          </div>
        } @else {
          <div class="mt-2">
            <label class="clr-control-label">Running-config initiale (simulateur)</label>
            <textarea class="mono-editor" rows="7" [(ngModel)]="form.running_config" placeholder="hostname ..."></textarea>
          </div>
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" (click)="deviceModalOpen = false">Annuler</button>
        <button type="button" class="btn btn-primary" (click)="saveDevice()" [disabled]="saving">
          {{ saving ? 'Enregistrement...' : 'Enregistrer' }}
        </button>
      </div>
    </clr-modal>

    <!-- Assign Configlet Modal -->
    <clr-modal [(clrModalOpen)]="assignModalOpen" [clrModalSize]="'lg'">
      <h3 class="modal-title">Associer un configlet — {{ assignTarget?.hostname }}</h3>
      <div class="modal-body">
        @if (assignTarget) {
          <clr-alert clrAlertType="info" [clrAlertClosable]="false">
            <clr-alert-item>
              <span class="alert-text">
                L'association ou la modification du configlet créera automatiquement une <strong>tâche</strong> avec le diff
                entre la configuration active et le configlet choisi. Elle devra ensuite être ajoutée à un <strong>Change Control</strong> et approuvée.
              </span>
            </clr-alert-item>
          </clr-alert>

          <div class="mt-2">
            <label class="clr-control-label">
              Configlet compatible ({{ assignTarget.platform_display }} ou Multi-plateforme)
            </label>
            <select class="clr-select w-full" [(ngModel)]="selectedConfigletId">
              <option [ngValue]="null">— Aucun (détacher le configlet) —</option>
              @for (c of compatibleConfiglets; track c.id) {
                <option [ngValue]="c.id">{{ c.name }} (v{{ c.version }} — {{ c.platform_display }})</option>
              }
            </select>
          </div>

          @if (previewConfiglet) {
            <div class="mt-2">
              <div class="small muted mb-1">Aperçu du configlet sélectionné :</div>
              <pre class="mono-log">{{ previewConfiglet.content }}</pre>
            </div>
          }
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" (click)="assignModalOpen = false">Annuler</button>
        <button type="button" class="btn btn-primary" (click)="confirmAssign()" [disabled]="saving">
          Associer et créer la tâche
        </button>
      </div>
    </clr-modal>

    <!-- Diff Modal -->
    <clr-modal [(clrModalOpen)]="diffModalOpen" [clrModalSize]="'xl'">
      <h3 class="modal-title">Diff — {{ diffData?.hostname }}</h3>
      <div class="modal-body">
        @if (diffLoading) {
          <span class="spinner spinner-inline"></span> Calcul du diff...
        } @else if (diffData) {
          <app-diff-viewer
            [title]="'Équipement : ' + diffData.hostname + (diffData.configlet_name ? ' vs ' + diffData.configlet_name : '')"
            [unifiedDiff]="diffData.diff_unified"
            [rows]="diffData.diff_rows"
            [stats]="diffData.diff_stats"
          ></app-diff-viewer>
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-primary" (click)="diffModalOpen = false">Fermer</button>
      </div>
    </clr-modal>

    <!-- Connection Test Modal -->
    <clr-modal [(clrModalOpen)]="testModalOpen" [clrModalSize]="'md'">
      <h3 class="modal-title">Test de connexion</h3>
      <div class="modal-body">
        @if (testOutput) {
          <clr-alert [clrAlertType]="testOutput.success ? 'success' : 'danger'" [clrAlertClosable]="false">
            <clr-alert-item><span class="alert-text">{{ testOutput.message }}</span></clr-alert-item>
          </clr-alert>
          <pre class="mono-log mt-2">{{ testOutput.log || testOutput.error }}</pre>
        }
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-primary" (click)="testModalOpen = false">Fermer</button>
      </div>
    </clr-modal>
  `,
})
export class DevicesComponent implements OnInit {
  devices: Device[] = [];
  configlets: Configlet[] = [];
  loading = true;
  saving = false;

  search = '';
  filterPlatform = '';
  filterStatus = '';

  deviceModalOpen = false;
  editingDevice: Device | null = null;
  form: Partial<Device> = this.defaultForm();

  assignModalOpen = false;
  assignTarget: Device | null = null;
  selectedConfigletId: number | null = null;

  diffModalOpen = false;
  diffLoading = false;
  diffData: DeviceDiffResponse | null = null;

  testModalOpen = false;
  testOutput: { success: boolean; message: string; log: string; error?: string } | null = null;

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService,
    private router: Router
  ) {}

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get filteredDevices(): Device[] {
    const q = this.search.trim().toLowerCase();
    return this.devices.filter((d) => {
      if (this.filterPlatform && d.platform !== this.filterPlatform) return false;
      if (this.filterStatus && d.status !== this.filterStatus) return false;
      if (!q) return true;
      return (
        d.hostname.toLowerCase().includes(q) ||
        d.management_ip.toLowerCase().includes(q) ||
        (d.site || '').toLowerCase().includes(q) ||
        (d.configlet_name || '').toLowerCase().includes(q)
      );
    });
  }

  get compatibleConfiglets(): Configlet[] {
    if (!this.assignTarget) return [];
    return this.configlets.filter(
      (c) => c.platform === 'any' || c.platform === this.assignTarget?.platform
    );
  }

  get previewConfiglet(): Configlet | undefined {
    return this.configlets.find((c) => c.id === this.selectedConfigletId);
  }

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.getDevices().subscribe({
      next: (list) => {
        this.devices = list;
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
    this.api.getConfiglets().subscribe({
      next: (list) => (this.configlets = list),
    });
  }

  private defaultForm(): Partial<Device> {
    return {
      hostname: '',
      management_ip: '',
      platform: 'eos' as Platform,
      model: '',
      os_version: '',
      site: '',
      connection_mode: 'simulated' as ConnectionMode,
      transport: 'simulated' as Transport,
      ssh_port: 22,
      api_port: 443,
      username: '',
      password: '',
      running_config: '!\nhostname NEW-DEVICE\n!\nend',
    };
  }

  onModeChange(mode: ConnectionMode): void {
    this.form.transport = mode === 'simulated' ? 'simulated' : 'ssh_netmiko';
  }

  openCreateModal(): void {
    this.editingDevice = null;
    this.form = this.defaultForm();
    this.deviceModalOpen = true;
  }

  openEditModal(d: Device): void {
    this.editingDevice = d;
    this.form = {
      hostname: d.hostname,
      management_ip: d.management_ip,
      platform: d.platform,
      model: d.model,
      os_version: d.os_version,
      site: d.site,
      connection_mode: d.connection_mode,
      transport: d.transport,
      ssh_port: d.ssh_port,
      api_port: d.api_port,
      username: d.username,
      password: '',
      running_config: d.running_config,
    };
    this.deviceModalOpen = true;
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error('Hostname et IP de management sont requis.');
      return;
    }
    this.saving = true;
    const req = this.editingDevice
      ? this.api.updateDevice(this.editingDevice.id, this.form)
      : this.api.createDevice(this.form);

    req.subscribe({
      next: () => {
        this.saving = false;
        this.deviceModalOpen = false;
        this.toast.success(this.editingDevice ? 'Équipement mis à jour.' : 'Équipement ajouté.');
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de la sauvegarde.');
      },
    });
  }

  deleteDevice(d: Device): void {
    if (!confirm(`Supprimer l'équipement ${d.hostname} ?`)) return;
    this.api.deleteDevice(d.id).subscribe({
      next: () => {
        this.toast.success(`${d.hostname} supprimé.`);
        this.load();
      },
      error: () => this.toast.error('Impossible de supprimer cet équipement.'),
    });
  }

  openAssignModal(d: Device): void {
    this.assignTarget = d;
    this.selectedConfigletId = d.configlet;
    this.assignModalOpen = true;
  }

  confirmAssign(): void {
    if (!this.assignTarget) return;
    this.saving = true;
    this.api.assignConfiglet(this.assignTarget.id, this.selectedConfigletId).subscribe({
      next: (res) => {
        this.saving = false;
        this.assignModalOpen = false;
        this.toast.success(
          `Configlet associé à ${res.device.hostname}. Tâche #${res.task.id} créée (+${res.task.diff_stats.added} / -${res.task.diff_stats.removed}).`
        );
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.toast.error(err?.error?.detail || 'Erreur lors de l\'association.');
      },
    });
  }

  openDiffModal(d: Device): void {
    this.diffData = null;
    this.diffLoading = true;
    this.diffModalOpen = true;
    this.api.getDeviceDiff(d.id).subscribe({
      next: (data) => {
        this.diffData = data;
        this.diffLoading = false;
      },
      error: () => {
        this.diffLoading = false;
        this.toast.error('Impossible de récupérer le diff.');
      },
    });
  }

  testConnection(d: Device): void {
    this.api.testDeviceConnection(d.id).subscribe({
      next: (res) => {
        this.testOutput = res;
        this.testModalOpen = true;
      },
      error: (err) => {
        this.testOutput = {
          success: false,
          message: err?.error?.message || 'Échec de connexion',
          log: err?.error?.log || err?.error?.error || 'Erreur inconnue',
        };
        this.testModalOpen = true;
        this.load();
      },
    });
  }

  syncRunning(d: Device): void {
    this.api.syncDeviceRunningConfig(d.id).subscribe({
      next: (res) => {
        this.toast.success(res.message);
        this.load();
      },
      error: (err) => this.toast.error(err?.error?.message || 'Erreur de synchronisation.'),
    });
  }

  statusBadgeClass(status: string): string {
    switch (status) {
      case 'in_sync':
        return 'label-success';
      case 'out_of_sync':
        return 'label-warning';
      case 'unreachable':
        return 'label-danger';
      default:
        return '';
    }
  }
}
