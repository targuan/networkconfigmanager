import { ChangeDetectorRef, Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  codeIcon,
  pencilIcon,
  refreshIcon,
  trashIcon,
  worldIcon,
} from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  Configlet,
  ConnectionMode,
  Device,
  DeviceDiffResponse,
  Transport,
} from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { BreadcrumbsComponent } from "../../components/breadcrumbs/breadcrumbs.component";

@Component({
  selector: "app-device-detail",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    ClrIcon,
    DiffViewerComponent,
    BreadcrumbsComponent,
    TranslatePipe,
  ],
  templateUrl: "./device-detail.component.html",
})
export class DeviceDetailComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(
      codeIcon,
      pencilIcon,
      refreshIcon,
      trashIcon,
      worldIcon,
    );
  }
  device: Device | null = null;
  configlets: Configlet[] = [];
  loading = true;
  saving = false;
  deviceId = 0;

  editModalOpen = false;
  form: Partial<Device> = {};

  assignModalOpen = false;
  selectedConfigletId: number | null = null;

  diffLoading = false;
  diffData: DeviceDiffResponse | null = null;

  historyLoading = false;
  configHistory: {
    id: number;
    captured_at: string;
    source: string;
    source_display: string;
  }[] = [];
  historyDiff: DeviceDiffResponse | null = null;
  historyDiffLoading = false;
  selectedSnapshotId: number | null = null;

  testLoading = false;
  testOutput: {
    success: boolean;
    message: string;
    log: string;
    error?: string;
  } | null = null;

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  get compatibleConfiglets(): Configlet[] {
    if (!this.device) return [];
    return this.configlets.filter((c) => {
      if (c.platform !== "any" && c.platform !== this.device?.platform)
        return false;
      return (
        c.assigned_devices.length === 0 ||
        c.assigned_devices.some((d) => d.id === this.device?.id)
      );
    });
  }

  get previewConfiglet(): Configlet | undefined {
    return this.configlets.find((c) => c.id === this.selectedConfigletId);
  }

  ngOnInit(): void {
    this.deviceId = Number(this.route.snapshot.paramMap.get("id"));
    this.load();
    this.loadConfigHistory();
    this.api.getConfiglets().subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.configlets = res.results;
      },
    });
  }

  loadConfigHistory(): void {
    this.historyLoading = true;
    this.api.getDeviceConfigHistory(this.deviceId).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.configHistory = res.snapshots;
        this.historyLoading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.historyLoading = false;
      },
    });
  }

  compareSnapshot(snapshotId: number): void {
    this.selectedSnapshotId = snapshotId;
    this.historyDiffLoading = true;
    this.api.getDeviceConfigSnapshot(this.deviceId, snapshotId).subscribe({
      next: (data) => {
        this.cdr.markForCheck();
        this.historyDiff = data;
        this.historyDiffLoading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.historyDiffLoading = false;
        this.toast.error(this.translate.instant("deviceDetail.compareError"));
      },
    });
  }

  load(): void {
    this.loading = true;
    this.api.getDevice(this.deviceId).subscribe({
      next: (d) => {
        this.cdr.markForCheck();
        this.device = d;
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
        this.toast.error(this.translate.instant("deviceDetail.notFound"));
        this.router.navigate(["/devices"]);
      },
    });
    this.loadDiff();
  }

  loadDiff(): void {
    this.diffLoading = true;
    this.api.getDeviceDiff(this.deviceId).subscribe({
      next: (data) => {
        this.cdr.markForCheck();
        this.diffData = data;
        this.diffLoading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.diffLoading = false;
        this.toast.error(this.translate.instant("deviceDetail.diffError"));
      },
    });
  }

  openEditModal(): void {
    if (!this.device) return;
    const d = this.device;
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
    this.editModalOpen = true;
  }

  onModeChange(mode: ConnectionMode): void {
    this.form.transport = mode === "simulated" ? "simulated" : "ssh_netmiko";
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error(this.translate.instant("devices.requiredFields"));
      return;
    }
    this.saving = true;
    this.api.updateDevice(this.deviceId, this.form).subscribe({
      next: () => {
        this.cdr.markForCheck();
        this.saving = false;
        this.editModalOpen = false;
        this.toast.success(this.translate.instant("deviceDetail.updated"));
        this.load();
      },
      error: (err) => {
        this.cdr.markForCheck();
        this.saving = false;
        this.toast.error(
          err?.error?.detail || this.translate.instant("devices.saveError"),
        );
      },
    });
  }

  openAssignModal(): void {
    if (!this.device) return;
    this.selectedConfigletId = this.device.configlet;
    this.assignModalOpen = true;
  }

  confirmAssign(): void {
    this.saving = true;
    this.api
      .assignConfiglet(this.deviceId, this.selectedConfigletId)
      .subscribe({
        next: (res) => {
          this.cdr.markForCheck();
          this.saving = false;
          this.assignModalOpen = false;
          this.toast.success(
            this.translate.instant("deviceDetail.assignedSuccess", {
              hostname: res.device.hostname,
            }),
          );
          this.load();
        },
        error: (err) => {
          this.cdr.markForCheck();
          this.saving = false;
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("deviceDetail.assignError"),
          );
        },
      });
  }

  testConnection(): void {
    this.testLoading = true;
    this.testOutput = null;
    this.api.testDeviceConnection(this.deviceId).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.testOutput = res;
        this.testLoading = false;
      },
      error: (err) => {
        this.cdr.markForCheck();
        this.testOutput = {
          success: false,
          message:
            err?.error?.message ||
            this.translate.instant("deviceDetail.connectionFailed"),
          log:
            err?.error?.log ||
            err?.error?.error ||
            this.translate.instant("deviceDetail.unknownError"),
        };
        this.testLoading = false;
        this.load();
      },
    });
  }

  syncRunning(): void {
    this.api.syncDeviceRunningConfig(this.deviceId).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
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
    if (!this.device) return;
    if (
      !confirm(
        this.translate.instant("deviceDetail.confirmDelete", {
          hostname: this.device.hostname,
        }),
      )
    )
      return;
    this.api.deleteDevice(this.deviceId).subscribe({
      next: () => {
        this.cdr.markForCheck();
        this.toast.success(
          this.translate.instant("deviceDetail.deletedSuccess", {
            hostname: this.device?.hostname,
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
