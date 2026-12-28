import {
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ClarityModule } from "@clr/angular";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  Configlet,
  ConfigletRevision,
  TargetPlatform,
} from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-configlets",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, PaginationComponent],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./configlets.component.html",
})
export class ConfigletsComponent implements OnInit {
  configlets: Configlet[] = [];
  selected: Configlet | null = null;
  creatingNew = false;
  search = "";
  saving = false;
  revisions: ConfigletRevision[] = [];
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;

  form = {
    name: "",
    description: "",
    platform: "eos" as TargetPlatform,
    content: "",
    comment: "",
  };

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  ngOnInit(): void {
    this.load();
  }

  applyFilters(): void {
    this.page = 1;
    this.load();
  }

  onPageChange(page: number): void {
    this.page = page;
    this.load();
  }

  load(selectId?: number): void {
    this.api.getConfiglets(undefined, this.page, this.search).subscribe({
      next: (res) => {
        const list = res.results;
        this.configlets = list;
        this.totalCount = res.count;
        this.hasNext = Boolean(res.next);
        this.hasPrevious = Boolean(res.previous);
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
      comment: "",
    };
    this.revisions = [];
  }

  startCreate(): void {
    this.creatingNew = true;
    this.selected = null;
    this.form = {
      name: "",
      description: "",
      platform: "eos",
      content: "!\n! Saisissez votre configuration ici\n!\nend",
      comment: "Création initiale",
    };
  }

  loadRevisions(id: number): void {
    this.api.getConfigletRevisions(id).subscribe({
      next: (revs) => (this.revisions = revs),
    });
  }

  save(): void {
    if (!this.form.name.trim()) {
      this.toast.error("Le nom du configlet est requis.");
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
          this.toast.error(
            err?.error?.name?.[0] ||
              err?.error?.detail ||
              "Erreur lors de la création.",
          );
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
              : `Configlet mis à jour (v${updated.version}).`,
          );
          this.load(updated.id);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(
            err?.error?.detail || "Erreur lors de la mise à jour.",
          );
        },
      });
    }
  }

  deleteSelected(): void {
    if (!this.selected) return;
    if (!confirm(`Supprimer le configlet "${this.selected.name}" ?`)) return;
    this.api.deleteConfiglet(this.selected.id).subscribe({
      next: () => {
        this.toast.success("Configlet supprimé.");
        this.selected = null;
        this.load();
      },
      error: () => this.toast.error("Impossible de supprimer ce configlet."),
    });
  }
}
