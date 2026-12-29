import { Component, OnInit, inject, model, signal } from "@angular/core";
import { NgClass } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClrDatagridModule, ClrModalModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, playIcon, plusIcon } from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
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
    NgClass,
    FormsModule,
    ClrDatagridModule,
    ClrModalModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./devices.component.html",
})
export class DevicesComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(playIcon, plusIcon);
  }
  devices = signal<Device[]>([]);
  loading = signal(true);
  saving = signal(false);

  search = "";
  filterPlatform = "";
  filterStatus = "";
  view: "table" | "cards" = "table";
  page = 1;
  totalCount = signal(0);
  hasNext = signal(false);
  hasPrevious = signal(false);

  createModalOpen = model(false);
  form: Partial<Device> = this.defaultForm();

  selectedDevices = model<Device[]>([]);
  applying = signal(false);

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private translate = inject(TranslateService);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.search = qp.get("search") || "";
    this.filterPlatform = qp.get("platform") || "";
    this.filterStatus = qp.get("status") || "";
    this.view = qp.get("view") === "cards" ? "cards" : "table";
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
        view: this.view === "cards" ? "cards" : null,
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
  }

  load(): void {
    this.loading.set(true);
    this.api
      .getDevices({
        page: this.page,
        search: this.search,
        platform: this.filterPlatform,
        status: this.filterStatus,
      })
      .subscribe({
        next: (res) => {
          this.devices.set(res.results);
          this.totalCount.set(res.count);
          this.hasNext.set(Boolean(res.next));
          this.hasPrevious.set(Boolean(res.previous));
          this.loading.set(false);
        },
        error: () => {
          this.loading.set(false);
        },
      });
  }

  openDetail(d: Device): void {
    this.router.navigate(["/devices", d.id]);
  }

  setView(view: "table" | "cards"): void {
    this.view = view;
    this.updateQueryParams();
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
    this.createModalOpen.set(true);
  }

  saveDevice(): void {
    if (!this.form.hostname || !this.form.management_ip) {
      this.toast.error(this.translate.instant("devices.requiredFields"));
      return;
    }
    this.saving.set(true);
    this.api.createDevice(this.form).subscribe({
      next: () => {
        this.saving.set(false);
        this.createModalOpen.set(false);
        this.toast.success(this.translate.instant("deviceDetail.added"));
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

  applyIntendedSelected(): void {
    if (this.selectedDevices().length === 0) return;
    this.applying.set(true);
    this.api
      .bulkApplyIntended(this.selectedDevices().map((d) => d.id))
      .subscribe({
        next: (res) => {
          this.applying.set(false);
          this.selectedDevices.set([]);
          this.toast.success(
            this.translate.instant("devices.applyIntendedSuccess", {
              created: res.created.length,
              skipped: res.skipped.length,
            }),
          );
          this.load();
        },
        error: (err) => {
          this.applying.set(false);
          this.toast.error(
            err?.error?.detail ||
              this.translate.instant("devices.applyIntendedError"),
          );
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
