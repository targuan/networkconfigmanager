import { Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  Configlet,
  ConfigletRevision,
  TargetPlatform,
} from "../../models/api.models";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";

@Component({
  selector: "app-configlet-detail",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterLink,
    ClarityModule,
    BreadcrumbsComponent,
  ],
  templateUrl: "./configlet-detail.component.html",
})
export class ConfigletDetailComponent implements OnInit {
  configlet: Configlet | null = null;
  creatingNew = false;
  loading = true;
  saving = false;
  revisions: ConfigletRevision[] = [];
  configletId = 0;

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
  private route = inject(ActivatedRoute);
  private router = inject(Router);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  ngOnInit(): void {
    const idParam = this.route.snapshot.paramMap.get("id");
    this.creatingNew = idParam === "new" || idParam === null;
    if (this.creatingNew) {
      this.loading = false;
      this.form = {
        name: "",
        description: "",
        platform: "eos",
        content: "!\n! Saisissez votre configuration ici\n!\nend",
        comment: "Création initiale",
      };
    } else {
      this.configletId = Number(idParam);
      this.load();
    }
  }

  load(): void {
    this.loading = true;
    this.api.getConfiglet(this.configletId).subscribe({
      next: (c) => {
        this.configlet = c;
        this.form = {
          name: c.name,
          description: c.description,
          platform: c.platform,
          content: c.content,
          comment: "",
        };
        this.loading = false;
      },
      error: () => {
        this.loading = false;
        this.toast.error("Configlet introuvable.");
        this.router.navigate(["/configlets"]);
      },
    });
  }

  loadRevisions(): void {
    this.api.getConfigletRevisions(this.configletId).subscribe({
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
          this.toast.success(`Configlet "${created.name}" créé.`);
          this.router.navigate(["/configlets", created.id]);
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
    } else if (this.configlet) {
      this.api.updateConfiglet(this.configlet.id, this.form).subscribe({
        next: (updated) => {
          this.saving = false;
          const count = updated.created_tasks_count || 0;
          this.toast.success(
            count > 0
              ? `Configlet mis à jour (v${updated.version}). ${count} tâche(s) générée(s) automatiquement.`
              : `Configlet mis à jour (v${updated.version}).`,
          );
          this.configlet = updated;
          this.form.comment = "";
          this.loadRevisions();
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

  deleteConfiglet(): void {
    if (!this.configlet) return;
    if (!confirm(`Supprimer le configlet "${this.configlet.name}" ?`)) return;
    this.api.deleteConfiglet(this.configlet.id).subscribe({
      next: () => {
        this.toast.success("Configlet supprimé.");
        this.router.navigate(["/configlets"]);
      },
      error: () => this.toast.error("Impossible de supprimer ce configlet."),
    });
  }
}
