import { Component, CUSTOM_ELEMENTS_SCHEMA, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ClarityModule } from '@clr/angular';
import { ApiService } from '../../services/api.service';
import { AuthService } from '../../services/auth.service';
import { ToastService } from '../../services/toast.service';
import { Configlet, ConfigletRevision, TargetPlatform } from '../../models/api.models';

@Component({
  selector: 'app-configlets',
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="page-header">
      <div>
        <h1>Configlets</h1>
        <p class="subtitle">Blocs de configuration réutilisables — toute mise à jour génère automatiquement une tâche sur les équipements associés</p>
      </div>
      <div class="page-actions">
        @if (canEdit) {
          <button class="btn btn-primary btn-sm" (click)="startCreate()">
            <cds-icon shape="plus"></cds-icon> Nouveau configlet
          </button>
        }
      </div>
    </div>

    <div class="configlet-layout">
      <!-- Left List -->
      <div class="configlet-list-panel">
        <div style="padding:0.65rem;border-bottom:1px solid #e2e8f0;background:#f8fafc;">
          <input
            type="text"
            class="clr-input w-full"
            style="background:#fff;border:1px solid #cbd5e1;border-radius:3px;padding:0.25rem 0.55rem;"
            placeholder="Filtrer les configlets..."
            [(ngModel)]="search"
          />
        </div>
        @if (filteredConfiglets.length === 0) {
          <div style="padding:1.25rem;" class="muted small">Aucun configlet trouvé.</div>
        } @else {
          @for (c of filteredConfiglets; track c.id) {
            <div
              class="configlet-list-item"
              [class.selected]="selected?.id === c.id && !creatingNew"
              (click)="selectConfiglet(c)"
            >
              <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
                <strong style="font-size:0.82rem;color:#0f172a;">{{ c.name }}</strong>
                <span class="muted small">v{{ c.version }}</span>
              </div>
              <div class="flex-row mt-1" style="gap:0.4rem;">
                <span class="platform-chip" [ngClass]="'platform-' + c.platform">{{ c.platform_display }}</span>
                <span class="muted small">{{ c.device_count }} éq.</span>
              </div>
            </div>
          }
        }
      </div>

      <!-- Right Editor -->
      <div class="configlet-editor-panel">
        @if (!selected && !creatingNew) {
          <div class="empty-state" style="border:none;">
            Sélectionnez un configlet à gauche ou créez-en un nouveau.
          </div>
        } @else {
          <div class="flex-row" style="justify-content:space-between;margin-bottom:0.75rem;">
            <div>
              <h2 style="margin:0;font-size:1.1rem;font-weight:600;">
                {{ creatingNew ? 'Créer un configlet' : selected?.name }}
                @if (!creatingNew && selected) {
                  <span class="label label-info" style="margin-left:0.4rem;">v{{ selected.version }}</span>
                }
              </h2>
            </div>
            @if (!creatingNew && selected && canEdit) {
              <button class="btn btn-sm btn-danger-outline" (click)="deleteSelected()">
                <cds-icon shape="trash"></cds-icon> Supprimer
              </button>
            }
          </div>

          <clr-tabs>
            <clr-tab>
              <button clrTabLink>Éditeur</button>
              <clr-tab-content *clrIfActive>
                <div class="clr-row mt-2">
                  <div class="clr-col-md-6 clr-col-12">
                    <label class="clr-control-label">Nom du configlet *</label>
                    <input class="clr-input w-full" [(ngModel)]="form.name" [disabled]="!canEdit" placeholder="EOS-Leaf-VLANs" />
                  </div>
                  <div class="clr-col-md-6 clr-col-12">
                    <label class="clr-control-label">Plateforme cible</label>
                    <select class="clr-select w-full" [(ngModel)]="form.platform" [disabled]="!canEdit">
                      <option value="eos">Arista EOS</option>
                      <option value="iosxe">Cisco IOS XE</option>
                      <option value="ios">Cisco IOS</option>
                      <option value="any">Multi-plateforme</option>
                    </select>
                  </div>
                </div>

                <div class="mt-2">
                  <label class="clr-control-label">Description</label>
                  <input class="clr-input w-full" [(ngModel)]="form.description" [disabled]="!canEdit" placeholder="Rôle de ce configlet..." />
                </div>

                @if (!creatingNew && selected && selected.assigned_devices.length > 0) {
                  <div class="mt-2">
                    <span class="small muted">Équipements associés (recevront une nouvelle tâche à l'enregistrement) :</span>
                    <div class="flex-row mt-1">
                      @for (d of selected.assigned_devices; track d.id) {
                        <span class="label" [ngClass]="d.status === 'in_sync' ? 'label-success' : 'label-warning'" style="margin:0;">
                          {{ d.hostname }}
                        </span>
                      }
                    </div>
                  </div>
                }

                <div class="mt-2">
                  <label class="clr-control-label">Contenu CLI</label>
                  <textarea
                    class="mono-editor"
                    rows="16"
                    [(ngModel)]="form.content"
                    [readonly]="!canEdit"
                    placeholder="! Saisissez les commandes CLI..."
                  ></textarea>
                </div>

                @if (canEdit) {
                  <div class="clr-row mt-2" style="align-items:flex-end;">
                    <div class="clr-col-md-8 clr-col-12">
                      <label class="clr-control-label">Note de révision (optionnelle)</label>
                      <input class="clr-input w-full" [(ngModel)]="form.comment" placeholder="Ex: Ajout VLAN 250 et serveur NTP secondaire" />
                    </div>
                    <div class="clr-col-md-4 clr-col-12" style="text-align:right;margin-top:0.5rem;">
                      <button class="btn btn-primary" (click)="save()" [disabled]="saving">
                        {{ saving ? 'Sauvegarde...' : (creatingNew ? 'Créer le configlet' : 'Enregistrer & générer tâches') }}
                      </button>
                    </div>
                  </div>
                }
              </clr-tab-content>
            </clr-tab>

            @if (!creatingNew && selected) {
              <clr-tab>
                <button clrTabLink (click)="loadRevisions(selected.id)">Historique des révisions</button>
                <clr-tab-content *clrIfActive>
                  @if (revisions.length === 0) {
                    <div class="muted small mt-2">Aucune révision enregistrée.</div>
                  } @else {
                    <div class="mt-2">
                      @for (rev of revisions; track rev.id) {
                        <div class="card mb-2">
                          <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;">
                            <span><strong>v{{ rev.version }}</strong> — {{ rev.comment || 'Mise à jour' }}</span>
                            <span class="muted small">{{ rev.author_username || 'system' }} · {{ rev.created_at | date:'dd/MM/yyyy HH:mm' }}</span>
                          </div>
                          <div class="card-block" style="padding:0;">
                            <pre class="mono-log" style="border-radius:0;">{{ rev.content }}</pre>
                          </div>
                        </div>
                      }
                    </div>
                  }
                </clr-tab-content>
              </clr-tab>
            }
          </clr-tabs>
        }
      </div>
    </div>
  `,
})
export class ConfigletsComponent implements OnInit {
  configlets: Configlet[] = [];
  selected: Configlet | null = null;
  creatingNew = false;
  search = '';
  saving = false;
  revisions: ConfigletRevision[] = [];

  form = {
    name: '',
    description: '',
    platform: 'eos' as TargetPlatform,
    content: '',
    comment: '',
  };

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private toast: ToastService
  ) {}

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get filteredConfiglets(): Configlet[] {
    const q = this.search.trim().toLowerCase();
    if (!q) return this.configlets;
    return this.configlets.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q) ||
        c.platform.toLowerCase().includes(q)
    );
  }

  ngOnInit(): void {
    this.load();
  }

  load(selectId?: number): void {
    this.api.getConfiglets().subscribe({
      next: (list) => {
        this.configlets = list;
        if (selectId) {
          const found = list.find((c) => c.id === selectId);
          if (found) this.selectConfiglet(found);
        } else if (!this.selected && !this.creatingNew && list.length > 0) {
          this.selectConfiglet(list[0]);
        } else if (this.selected) {
          const updated = list.find((c) => c.id === this.selected?.id);
          if (updated) this.selected = updated;
        }
      },
    });
  }

  selectConfiglet(c: Configlet): void {
    this.creatingNew = false;
    this.selected = c;
    this.form = {
      name: c.name,
      description: c.description,
      platform: c.platform,
      content: c.content,
      comment: '',
    };
    this.revisions = [];
  }

  startCreate(): void {
    this.creatingNew = true;
    this.selected = null;
    this.form = {
      name: '',
      description: '',
      platform: 'eos',
      content: '!\n! Saisissez votre configuration ici\n!\nend',
      comment: 'Création initiale',
    };
  }

  loadRevisions(id: number): void {
    this.api.getConfigletRevisions(id).subscribe({
      next: (revs) => (this.revisions = revs),
    });
  }

  save(): void {
    if (!this.form.name.trim()) {
      this.toast.error('Le nom du configlet est requis.');
      return;
    }
    this.saving = true;
    if (this.creatingNew) {
      this.api.createConfiglet(this.form).subscribe({
        next: (created) => {
          this.saving = false;
          this.creatingNew = false;
          this.toast.success(`Configlet "${created.name}" créé.`);
          this.load(created.id);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(err?.error?.name?.[0] || err?.error?.detail || 'Erreur lors de la création.');
        },
      });
    } else if (this.selected) {
      this.api.updateConfiglet(this.selected.id, this.form).subscribe({
        next: (updated) => {
          this.saving = false;
          const count = updated.created_tasks_count || 0;
          this.toast.success(
            count > 0
              ? `Configlet mis à jour (v${updated.version}). ${count} tâche(s) générée(s) automatiquement.`
              : `Configlet mis à jour (v${updated.version}).`
          );
          this.load(updated.id);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(err?.error?.detail || 'Erreur lors de la mise à jour.');
        },
      });
    }
  }

  deleteSelected(): void {
    if (!this.selected) return;
    if (!confirm(`Supprimer le configlet "${this.selected.name}" ?`)) return;
    this.api.deleteConfiglet(this.selected.id).subscribe({
      next: () => {
        this.toast.success('Configlet supprimé.');
        this.selected = null;
        this.load();
      },
      error: () => this.toast.error('Impossible de supprimer ce configlet.'),
    });
  }
}
