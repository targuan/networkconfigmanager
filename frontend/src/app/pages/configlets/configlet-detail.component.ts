import { Component, OnInit, inject, model, signal } from "@angular/core";
import { DatePipe, NgClass } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClrIfActive, ClrModalModule, ClrTabsModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, plusIcon, trashIcon } from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  Configlet,
  ConfigletRevision,
  ConfigletRevisionDiffResponse,
  TargetPlatform,
} from "../../models/api.models";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";

@Component({
  selector: "app-configlet-detail",
  standalone: true,
  imports: [
    DatePipe,
    NgClass,
    FormsModule,
    ClrModalModule,
    ClrTabsModule,
    ClrIfActive,
    ClrIcon,
    BreadcrumbsComponent,
    DiffViewerComponent,
    TranslatePipe,
  ],
  templateUrl: "./configlet-detail.component.html",
})
export class ConfigletDetailComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(plusIcon, trashIcon);
  }
  configlet = signal<Configlet | null>(null);
  creatingNew = false;
  loading = signal(true);
  saving = signal(false);
  revisions = signal<ConfigletRevision[]>([]);
  configletId = 0;

  form = {
    name: "",
    description: "",
    platform: "eos" as TargetPlatform,
    content: "",
    comment: "",
  };

  revisionModalOpen = model(false);
  revisionSaving = signal(false);
  revisionForm = { content: "", comment: "" };

  diffRevision: ConfigletRevision | null = null;
  diffBase = "running";
  diffLoading = signal(false);
  diffResult = signal<ConfigletRevisionDiffResponse | null>(null);
  diffError = signal("");

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  get hasAssociatedDevice(): boolean {
    return Boolean(this.configlet()?.assigned_devices.length);
  }

  ngOnInit(): void {
    const idParam = this.route.snapshot.paramMap.get("id");
    this.creatingNew = idParam === "new" || idParam === null;
    if (this.creatingNew) {
      this.loading.set(false);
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

  load(silent = false): void {
    if (!silent) this.loading.set(true);
    this.api.getConfiglet(this.configletId).subscribe({
      next: (c) => {
        this.configlet.set(c);
        this.form = {
          name: c.name,
          description: c.description,
          platform: c.platform,
          content: "",
          comment: "",
        };
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.toast.error(this.translate.instant("configletDetail.notFound"));
        this.router.navigate(["/configlets"]);
      },
    });
  }

  loadRevisions(): void {
    this.api.getConfigletRevisions(this.configletId).subscribe({
      next: (revs) => {
        this.revisions.set(revs);
      },
    });
  }

  save(): void {
    if (!this.form.name.trim()) {
      this.toast.error(this.translate.instant("configletDetail.nameRequired"));
      return;
    }
    this.saving.set(true);
    if (this.creatingNew) {
      this.api.createConfiglet(this.form).subscribe({
        next: (created) => {
          this.saving.set(false);
          this.toast.success(
            this.translate.instant("configletDetail.created", {
              name: created.name,
            }),
          );
          this.router.navigate(["/configlets", created.id]);
        },
        error: (err) => {
          this.saving.set(false);
          this.toast.error(
            err?.error?.name?.[0] ||
              err?.error?.detail ||
              this.translate.instant("configletDetail.createError"),
          );
        },
      });
    } else if (this.configlet()) {
      const current = this.configlet();
      this.api
        .updateConfiglet(current!.id, {
          name: this.form.name,
          description: this.form.description,
          platform: this.form.platform,
        })
        .subscribe({
          next: (updated) => {
            this.saving.set(false);
            this.toast.success(
              this.translate.instant("configletDetail.updated", {
                version: updated.version,
              }),
            );
            this.configlet.set(updated);
          },
          error: (err) => {
            this.saving.set(false);
            this.toast.error(
              err?.error?.detail ||
                this.translate.instant("configletDetail.updateError"),
            );
          },
        });
    }
  }

  openRevisionModal(): void {
    this.revisionForm = {
      content: this.configlet()?.intended_content || "",
      comment: "",
    };
    this.revisionModalOpen.set(true);
  }

  createRevision(): void {
    if (!this.revisionForm.content.trim()) {
      this.toast.error(
        this.translate.instant("configletDetail.revisionContentRequired"),
      );
      return;
    }
    this.revisionSaving.set(true);
    this.api
      .createConfigletRevision(this.configletId, this.revisionForm)
      .subscribe({
        next: (rev) => {
          this.revisionSaving.set(false);
          this.revisionModalOpen.set(false);
          this.toast.success(
            this.translate.instant("configletDetail.revisionCreated", {
              version: rev.version,
            }),
          );
          this.loadRevisions();
          this.load(true);
        },
        error: (err) => {
          this.revisionSaving.set(false);
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("configletDetail.updateError"),
          );
        },
      });
  }

  promote(rev: ConfigletRevision): void {
    this.saving.set(true);
    this.api.promoteConfigletRevision(this.configletId, rev.id).subscribe({
      next: (res) => {
        this.saving.set(false);
        const count = res.created_task_ids.length;
        this.toast.success(
          this.translate.instant(
            count > 0
              ? "configletDetail.promotedWithTasks"
              : "configletDetail.promoted",
            { version: rev.version, count },
          ),
        );
        this.configlet.set(res.configlet);
        this.loadRevisions();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("configletDetail.updateError"),
        );
      },
    });
  }

  openDiff(rev: ConfigletRevision): void {
    this.diffRevision = rev;
    this.diffResult.set(null);
    this.diffError.set("");
    if (this.hasAssociatedDevice) {
      this.diffBase = "running";
    } else {
      const other = this.revisions().find((r) => r.id !== rev.id);
      this.diffBase = other ? String(other.id) : "";
    }
    this.loadDiff();
  }

  loadDiff(): void {
    if (!this.diffRevision || !this.diffBase) return;
    if (this.diffBase === "running" && !this.hasAssociatedDevice) {
      this.diffResult.set(null);
      this.diffError.set(
        this.translate.instant("configletDetail.noDeviceRunning"),
      );
      return;
    }
    this.diffLoading.set(true);
    this.diffError.set("");
    this.api
      .getConfigletRevisionDiff(
        this.configletId,
        this.diffRevision.id,
        this.diffBase,
      )
      .subscribe({
        next: (res) => {
          this.diffResult.set(res);
          this.diffLoading.set(false);
        },
        error: (err) => {
          this.diffLoading.set(false);
          this.diffResult.set(null);
          this.diffError.set(
            err?.error?.detail ||
              this.translate.instant("configletDetail.diffError"),
          );
        },
      });
  }

  closeDiff(): void {
    this.diffRevision = null;
    this.diffResult.set(null);
    this.diffError.set("");
  }

  deleteConfiglet(): void {
    const configlet = this.configlet();
    if (!configlet) return;
    if (
      !confirm(
        this.translate.instant("configletDetail.confirmDelete", {
          name: configlet.name,
        }),
      )
    )
      return;
    this.api.deleteConfiglet(configlet.id).subscribe({
      next: () => {
        this.toast.success(this.translate.instant("configletDetail.deleted"));
        this.router.navigate(["/configlets"]);
      },
      error: () =>
        this.toast.error(this.translate.instant("configletDetail.deleteError")),
    });
  }
}
