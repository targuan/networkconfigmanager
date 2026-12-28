import {
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  Configlet,
  ConnectionMode,
  Device,
  DeviceDiffResponse,
  Platform,
  Transport,
} from "../../models/api.models";
import { DiffViewerComponent } from "../../components/diff-viewer/diff-viewer.component";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-devices",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    DiffViewerComponent,
    PaginationComponent,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./devices.component.html",
})
export class DevicesComponent implements OnInit {
  devices: Device[] = [];
  configlets: Configlet[] = [];
  loading = true;
  saving = false;

  search = "";
  filterPlatform = "";
  filterStatus = "";
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;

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
  testOutput: {
    success: boolean;
    message: string;
    log: string;
    error?: string;
  } | null = null;

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  get compatibleConfiglets(): Configlet[] {
    if (!this.assignTarget) return [];
    return this.configlets.filter(
      (c) => c.platform === "any" || c.platform === this.assignTarget?.platform,
    );
  }

  get previewConfiglet(): Configlet | undefined {
    return this.configlets.find((c) => c.id === this.selectedConfigletId);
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

  load(): void {
    this.loading = true;
    this.api
      .getDevices({
        page: this.page,
        search: this.search,
        platform: this.filterPlatform,
        status: this.filterStatus,
      })
      .subscribe({
        next: (res) => {
          this.devices = res.results;
          this.totalCount = res.count;
          this.hasNext = Boolean(res.next);
          this.hasPrevious = Boolean(res.previous);
          this.loading = false;
        },
        error: () => (this.loading = false),
      });
    this.api.getConfiglets().subscribe({
      next: (res) => (this.configlets = res.results),
    });
  }

  private defaultForm(): Partial<Device> {
    return {
      hostname: "",
      management_ip: "",
      platform: "eos" as Platform,
      model: "",
      os_version: "",
      site: "",
      connection_mode: "simulated" as ConnectionMode,
      transport: "simulated" as Transport,
      ssh_port: 22,
      api_port: 443,
      username: "",
      password: "",
      running_config: "!\nhostname NEW-DEVICE\n!\nend",
    };
  }

  onModeChange(mode: ConnectionMode): void {
    this.form.transport = mode === "simulated" ? "simulated" : "ssh_netmiko";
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
      password: "",
      running_config: d.running_config,
    };
    this.deviceModalOpen = true;
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error("Hostname et IP de management sont requis.");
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
        this.toast.success(
          this.editingDevice ? "Équipement mis à jour." : "Équipement ajouté.",
        );
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.toast.error(err?.error?.detail || "Erreur lors de la sauvegarde.");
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
      error: () => this.toast.error("Impossible de supprimer cet équipement."),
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
    this.api
      .assignConfiglet(this.assignTarget.id, this.selectedConfigletId)
      .subscribe({
        next: (res) => {
          this.saving = false;
          this.assignModalOpen = false;
          this.toast.success(
            `Configlet associé à ${res.device.hostname}. Tâche #${res.task.id} créée (+${res.task.diff_stats.added} / -${res.task.diff_stats.removed}).`,
          );
          this.load();
        },
        error: (err) => {
          this.saving = false;
          this.toast.error(
            err?.error?.detail || "Erreur lors de l'association.",
          );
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
        this.toast.error("Impossible de récupérer le diff.");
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
          message: err?.error?.message || "Échec de connexion",
          log: err?.error?.log || err?.error?.error || "Erreur inconnue",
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
      error: (err) =>
        this.toast.error(err?.error?.message || "Erreur de synchronisation."),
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
