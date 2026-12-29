import { ChangeDetectorRef, Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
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
    CommonModule,
    FormsModule,
    ClarityModule,
    ClrIcon,
    BreadcrumbsComponent,
    DiffViewerComponent,
    TranslatePipe,
  ],
  templateUrl: "./configlet-detail.component.html",
})
export class ConfigletDetailComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(plusIcon, trashIcon);
  }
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

  revisionModalOpen = false;
  revisionSaving = false;
  revisionForm = { content: "", comment: "" };

  diffRevision: ConfigletRevision | null = null;
  diffBase = "running";
  diffLoading = false;
  diffResult: ConfigletRevisionDiffResponse | null = null;
  diffError = "";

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
    return Boolean(this.configlet?.assigned_devices.length);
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

  load(silent = false): void {
    if (!silent) this.loading = true;
    this.api.getConfiglet(this.configletId).subscribe({
      next: (c) => {
        this.cdr.markForCheck();
        this.configlet = c;
        this.form = {
          name: c.name,
          description: c.description,
          platform: c.platform,
          content: "",
          comment: "",
        };
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
        this.toast.error(this.translate.instant("configletDetail.notFound"));
        this.router.navigate(["/configlets"]);
      },
    });
  }

  loadRevisions(): void {
    this.api.getConfigletRevisions(this.configletId).subscribe({
      next: (revs) => {
        this.cdr.markForCheck();
        this.revisions = revs;
      },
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
          this.cdr.markForCheck();
          this.saving = false;
          this.toast.success(
            this.translate.instant("configletDetail.created", {
              name: created.name,
            }),
          );
          this.router.navigate(["/configlets", created.id]);
        },
        error: (err) => {
          this.cdr.markForCheck();
          this.saving = false;
          this.toast.error(
            err?.error?.name?.[0] ||
              err?.error?.detail ||
              this.translate.instant("configletDetail.createError"),
          );
        },
      });
    } else if (this.configlet) {
      this.api
        .updateConfiglet(this.configlet.id, {
          name: this.form.name,
          description: this.form.description,
          platform: this.form.platform,
        })
        .subscribe({
          next: (updated) => {
            this.cdr.markForCheck();
            this.saving = false;
            this.toast.success(
              this.translate.instant("configletDetail.updated", {
                version: updated.version,
              }),
            );
            this.configlet = updated;
          },
          error: (err) => {
            this.cdr.markForCheck();
            this.saving = false;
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
      content: this.configlet?.intended_content || "",
      comment: "",
    };
    this.revisionModalOpen = true;
  }

  createRevision(): void {
    if (!this.revisionForm.content.trim()) {
      this.toast.error(
        this.translate.instant("configletDetail.revisionContentRequired"),
      );
      return;
    }
    this.revisionSaving = true;
    this.api
      .createConfigletRevision(this.configletId, this.revisionForm)
      .subscribe({
        next: (rev) => {
          this.cdr.markForCheck();
          this.revisionSaving = false;
          this.revisionModalOpen = false;
          this.toast.success(
            this.translate.instant("configletDetail.revisionCreated", {
              version: rev.version,
            }),
          );
          this.loadRevisions();
          this.load(true);
        },
        error: (err) => {
          this.cdr.markForCheck();
          this.revisionSaving = false;
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("configletDetail.updateError"),
          );
        },
      });
  }

  promote(rev: ConfigletRevision): void {
    this.saving = true;
    this.api.promoteConfigletRevision(this.configletId, rev.id).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.saving = false;
        const count = res.created_task_ids.length;
        this.toast.success(
          this.translate.instant(
            count > 0
              ? "configletDetail.promotedWithTasks"
              : "configletDetail.promoted",
            { version: rev.version, count },
          ),
        );
        this.configlet = res.configlet;
        this.loadRevisions();
      },
      error: (err) => {
        this.cdr.markForCheck();
        this.saving = false;
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("configletDetail.updateError"),
        );
      },
    });
  }

  openDiff(rev: ConfigletRevision): void {
    this.diffRevision = rev;
    this.diffResult = null;
    this.diffError = "";
    if (this.hasAssociatedDevice) {
      this.diffBase = "running";
    } else {
      const other = this.revisions.find((r) => r.id !== rev.id);
      this.diffBase = other ? String(other.id) : "";
    }
    this.loadDiff();
  }

  loadDiff(): void {
    if (!this.diffRevision || !this.diffBase) return;
    if (this.diffBase === "running" && !this.hasAssociatedDevice) {
      this.diffResult = null;
      this.diffError = this.translate.instant(
        "configletDetail.noDeviceRunning",
      );
      return;
    }
    this.diffLoading = true;
    this.diffError = "";
    this.api
      .getConfigletRevisionDiff(
        this.configletId,
        this.diffRevision.id,
        this.diffBase,
      )
      .subscribe({
        next: (res) => {
          this.cdr.markForCheck();
          this.diffResult = res;
          this.diffLoading = false;
        },
        error: (err) => {
          this.cdr.markForCheck();
          this.diffLoading = false;
          this.diffResult = null;
          this.diffError =
            err?.error?.detail ||
            this.translate.instant("configletDetail.diffError");
        },
      });
  }

  closeDiff(): void {
    this.diffRevision = null;
    this.diffResult = null;
    this.diffError = "";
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
        this.cdr.markForCheck();
        this.toast.success(this.translate.instant("configletDetail.deleted"));
        this.router.navigate(["/configlets"]);
      },
      error: () =>
        this.toast.error(this.translate.instant("configletDetail.deleteError")),
    });
  }
}
