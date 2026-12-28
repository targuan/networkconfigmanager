import { Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { ToastService } from "../../services/toast.service";
import {
  ConnectionMode,
  Device,
  Platform,
  Transport,
} from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-devices",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterLink,
    ClarityModule,
    PaginationComponent,
  ],
  templateUrl: "./devices.component.html",
})
export class DevicesComponent implements OnInit {
  devices: Device[] = [];
  loading = true;
  saving = false;

  search = "";
  filterPlatform = "";
  filterStatus = "";
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;

  createModalOpen = false;
  form: Partial<Device> = this.defaultForm();

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser?.can_edit_config);
  }

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.search = qp.get("search") || "";
    this.filterPlatform = qp.get("platform") || "";
    this.filterStatus = qp.get("status") || "";
    this.load();
  }

  applyFilters(): void {
    this.page = 1;
    this.updateQueryParams();
    this.load();
  }

  onPageChange(page: number): void {
    this.page = page;
    this.updateQueryParams();
    this.load();
  }

  private updateQueryParams(): void {
    this.router.navigate([], {
      relativeTo: this.route,
      queryParams: {
        page: this.page > 1 ? this.page : null,
        search: this.search || null,
        platform: this.filterPlatform || null,
        status: this.filterStatus || null,
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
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
  }

  openDetail(d: Device): void {
    this.router.navigate(["/devices", d.id]);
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
    this.form = this.defaultForm();
    this.createModalOpen = true;
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error("Hostname et IP de management sont requis.");
      return;
    }
    this.saving = true;
    this.api.createDevice(this.form).subscribe({
      next: () => {
        this.saving = false;
        this.createModalOpen = false;
        this.toast.success("Équipement ajouté.");
        this.load();
      },
      error: (err) => {
        this.saving = false;
        this.toast.error(err?.error?.detail || "Erreur lors de la sauvegarde.");
      },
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
