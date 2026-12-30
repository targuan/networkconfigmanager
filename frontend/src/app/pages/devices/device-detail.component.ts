import { Component, OnInit, inject, model, signal } from "@angular/core";
import { DatePipe, NgClass } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClrAlertModule, ClrModalModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  pencilIcon,
  plusIcon,
  refreshIcon,
  trashIcon,
  worldIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  ConnectionMode,
  Device,
  DeviceDiffResponse,
  ConfigurationRevision,
  ConfigurationRevisionDiffResponse,
} from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";

@Component({
  selector: "app-device-detail",
  standalone: true,
  imports: [
    DatePipe,
    NgClass,
    FormsModule,
    ClrAlertModule,
    ClrModalModule,
    ClrIcon,
    DiffViewerComponent,
    BreadcrumbsComponent,
    TranslatePipe,
  ],
  templateUrl: "./device-detail.component.html",
})
export class DeviceDetailComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(
      pencilIcon,
      plusIcon,
      refreshIcon,
      trashIcon,
      worldIcon,
    );
  }
  device = signal<Device | null>(null);
  loading = signal(true);
  saving = signal(false);
  deviceId = 0;

  editModalOpen = model(false);
  form: Partial<Device> = {};

  diffLoading = signal(false);
  diffData = signal<DeviceDiffResponse | null>(null);

  revisions = signal<ConfigurationRevision[]>([]);
  revisionModalOpen = model(false);
  revisionSaving = signal(false);
  revisionForm = { content: "", comment: "" };

  diffRevision: ConfigurationRevision | null = null;
  diffBase = "running";
  revDiffLoading = signal(false);
  diffResult = signal<ConfigurationRevisionDiffResponse | null>(null);
  diffError = signal("");

  historyLoading = signal(false);
  configHistory = signal<
    {
      id: number;
      captured_at: string;
      source: string;
      source_display: string;
    }[]
  >([]);
  historyDiff = signal<DeviceDiffResponse | null>(null);
  historyDiffLoading = signal(false);
  selectedSnapshotId: number | null = null;

  testLoading = signal(false);
  testOutput = signal<{
    success: boolean;
    message: string;
    log: string;
    error?: string;
  } | null>(null);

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
    this.deviceId = Number(this.route.snapshot.paramMap.get("id"));
    this.load();
    this.loadConfigHistory();
    this.loadRevisions();
  }

  loadRevisions(): void {
    this.api.getDeviceRevisions(this.deviceId).subscribe({
      next: (revs) => {
        this.revisions.set(revs);
      },
    });
  }

  openRevisionModal(): void {
    this.revisionForm = {
      content: this.device()?.intended_content || "",
      comment: "",
    };
    this.revisionModalOpen.set(true);
  }

  createRevision(): void {
    if (!this.revisionForm.content.trim()) {
      this.toast.error(
        this.translate.instant("deviceDetail.revisionContentRequired"),
      );
      return;
    }
    this.revisionSaving.set(true);
    this.api.createDeviceRevision(this.deviceId, this.revisionForm).subscribe({
      next: () => {
        this.revisionSaving.set(false);
        this.revisionModalOpen.set(false);
        this.toast.success(
          this.translate.instant("deviceDetail.revisionCreated"),
        );
        this.loadRevisions();
      },
      error: (err) => {
        this.revisionSaving.set(false);
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("deviceDetail.updateError"),
        );
      },
    });
  }

  promote(rev: ConfigurationRevision): void {
    this.saving.set(true);
    this.api.promoteDeviceRevision(this.deviceId, rev.id).subscribe({
      next: (res) => {
        this.saving.set(false);
        const count = res.created_task_ids.length;
        this.toast.success(
          this.translate.instant(
            count > 0
              ? "deviceDetail.promotedWithTasks"
              : "deviceDetail.promoted",
            { version: rev.version, count },
          ),
        );
        this.device.set(res.device);
        this.loadRevisions();
        this.loadDiff();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(
          err?.error?.detail ||
            this.translate.instant("deviceDetail.updateError"),
        );
      },
    });
  }

  openDiff(rev: ConfigurationRevision): void {
    this.diffRevision = rev;
    this.diffResult.set(null);
    this.diffError.set("");
    this.diffBase = "running";
    this.loadRevisionDiff();
  }

  loadRevisionDiff(): void {
    if (!this.diffRevision || !this.diffBase) return;
    this.revDiffLoading.set(true);
    this.diffError.set("");
    this.api
      .getDeviceRevisionDiff(this.deviceId, this.diffRevision.id, this.diffBase)
      .subscribe({
        next: (res) => {
          this.diffResult.set(res);
          this.revDiffLoading.set(false);
        },
        error: (err) => {
          this.revDiffLoading.set(false);
          this.diffResult.set(null);
          this.diffError.set(
            err?.error?.detail ||
              this.translate.instant("deviceDetail.diffError"),
          );
        },
      });
  }

  closeDiff(): void {
    this.diffRevision = null;
    this.diffResult.set(null);
    this.diffError.set("");
  }

  loadConfigHistory(): void {
    this.historyLoading.set(true);
    this.api.getDeviceConfigHistory(this.deviceId).subscribe({
      next: (res) => {
        this.configHistory.set(res.snapshots);
        this.historyLoading.set(false);
      },
      error: () => {
        this.historyLoading.set(false);
      },
    });
  }

  compareSnapshot(snapshotId: number): void {
    this.selectedSnapshotId = snapshotId;
    this.historyDiffLoading.set(true);
    this.api.getDeviceConfigSnapshot(this.deviceId, snapshotId).subscribe({
      next: (data) => {
        this.historyDiff.set(data);
        this.historyDiffLoading.set(false);
      },
      error: () => {
        this.historyDiffLoading.set(false);
        this.toast.error(this.translate.instant("deviceDetail.compareError"));
      },
    });
  }

  load(): void {
    this.loading.set(true);
    this.api.getDevice(this.deviceId).subscribe({
      next: (d) => {
        this.device.set(d);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.toast.error(this.translate.instant("deviceDetail.notFound"));
        this.router.navigate(["/devices"]);
      },
    });
    this.loadDiff();
  }

  loadDiff(): void {
    this.diffLoading.set(true);
    this.api.getDeviceDiff(this.deviceId).subscribe({
      next: (data) => {
        this.diffData.set(data);
        this.diffLoading.set(false);
      },
      error: () => {
        this.diffLoading.set(false);
        this.toast.error(this.translate.instant("deviceDetail.diffError"));
      },
    });
  }

  openEditModal(): void {
    const d = this.device();
    if (!d) return;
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
      password: "",
      running_config: d.running_config,
    };
    this.editModalOpen.set(true);
  }

  onModeChange(mode: ConnectionMode): void {
    this.form.transport = mode === "simulated" ? "simulated" : "ssh_netmiko";
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error(this.translate.instant("devices.requiredFields"));
      return;
    }
    this.saving.set(true);
    this.api.updateDevice(this.deviceId, this.form).subscribe({
      next: () => {
        this.saving.set(false);
        this.editModalOpen.set(false);
        this.toast.success(this.translate.instant("deviceDetail.updated"));
        this.load();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(
          err?.error?.detail || this.translate.instant("devices.saveError"),
        );
      },
    });
  }

  testConnection(): void {
    this.testLoading.set(true);
    this.testOutput.set(null);
    this.api.testDeviceConnection(this.deviceId).subscribe({
      next: (res) => {
        this.testOutput.set(res);
        this.testLoading.set(false);
      },
      error: (err) => {
        this.testOutput.set({
          success: false,
          message:
            err?.error?.message ||
            this.translate.instant("deviceDetail.connectionFailed"),
          log:
            err?.error?.log ||
            err?.error?.error ||
            this.translate.instant("deviceDetail.unknownError"),
        });
        this.testLoading.set(false);
        this.load();
      },
    });
  }

  syncRunning(): void {
    this.api.syncDeviceRunningConfig(this.deviceId).subscribe({
      next: (res) => {
        this.toast.success(res.message);
        this.load();
      },
      error: (err) =>
        this.toast.error(
          err?.error?.message ||
            this.translate.instant("deviceDetail.syncError"),
        ),
    });
  }

  deleteDevice(): void {
    const device = this.device();
    if (!device) return;
    if (
      !confirm(
        this.translate.instant("deviceDetail.confirmDelete", {
          hostname: device.hostname,
        }),
      )
    )
      return;
    this.api.deleteDevice(this.deviceId).subscribe({
      next: () => {
        this.toast.success(
          this.translate.instant("deviceDetail.deletedSuccess", {
            hostname: device.hostname,
          }),
        );
        this.router.navigate(["/devices"]);
      },
      error: () =>
        this.toast.error(this.translate.instant("deviceDetail.deleteError")),
    });
  }

  statusBadgeClass(status: string): string {
    switch (status) {
      case "in_sync":
        return "label-success";
      case "out_of_sync":
        return "label-warning";
      case "unreachable":
        return "label-danger";
      default:
        return "";
    }
  }
}
