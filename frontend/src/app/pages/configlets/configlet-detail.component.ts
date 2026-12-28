import { Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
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
    ClarityModule,
    BreadcrumbsComponent,
    TranslatePipe,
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
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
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
        content: "!\n! Enter your configuration here\n!\nend",
        comment: this.translate.instant("configletDetail.initialComment"),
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
        this.toast.error(this.translate.instant("configletDetail.notFound"));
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
      this.toast.error(this.translate.instant("configletDetail.nameRequired"));
      return;
    }
    this.saving = true;
    if (this.creatingNew) {
      this.api.createConfiglet(this.form).subscribe({
        next: (created) => {
          this.saving = false;
          this.toast.success(
            this.translate.instant("configletDetail.created", {
              name: created.name,
            }),
          );
          this.router.navigate(["/configlets", created.id]);
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(
            err?.error?.name?.[0] ||
              err?.error?.detail ||
              this.translate.instant("configletDetail.createError"),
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
              ? this.translate.instant("configletDetail.updatedWithTasks", {
                  version: updated.version,
                  count,
                })
              : this.translate.instant("configletDetail.updated", {
                  version: updated.version,
                }),
          );
          this.configlet = updated;
          this.form.comment = "";
          this.loadRevisions();
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("configletDetail.updateError"),
          );
        },
      });
    }
  }

  deleteConfiglet(): void {
    if (!this.configlet) return;
    if (
      !confirm(
        this.translate.instant("configletDetail.confirmDelete", {
          name: this.configlet.name,
        }),
      )
    )
      return;
    this.api.deleteConfiglet(this.configlet.id).subscribe({
      next: () => {
        this.toast.success(this.translate.instant("configletDetail.deleted"));
        this.router.navigate(["/configlets"]);
      },
      error: () =>
        this.toast.error(this.translate.instant("configletDetail.deleteError")),
    });
  }
}
