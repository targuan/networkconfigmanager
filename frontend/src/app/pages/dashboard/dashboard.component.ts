import {
  ChangeDetectorRef,
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  refreshIcon,
  switchIcon,
} from "@clr/angular/icon";
import { TranslatePipe } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { DashboardStats } from "../../models/api.models";

@Component({
  selector: "app-dashboard",
  standalone: true,
  imports: [CommonModule, RouterLink, ClarityModule, ClrIcon, TranslatePipe],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./dashboard.component.html",
})
export class DashboardComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(refreshIcon, switchIcon);
  }
  stats: DashboardStats | null = null;
  loading = true;

  private api = inject(ApiService);
  private router = inject(Router);

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.api.getDashboardStats().subscribe({
      next: (data) => {
        this.cdr.markForCheck();
        this.stats = data;
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
      },
    });
  }

  get platformRows(): {
    key: string;
    label: string;
    count: number;
    pct: number;
  }[] {
    if (!this.stats) return [];
    const total = this.stats.totals.devices || 1;
    const defs = [
      { key: "eos", label: "Arista EOS" },
      { key: "iosxe", label: "Cisco IOS XE" },
      { key: "ios", label: "Cisco IOS" },
    ];
    return defs.map((d) => {
      const count = this.stats?.devices_by_platform[d.key] || 0;
      return { ...d, count, pct: Math.round((count / total) * 100) };
    });
  }

  go(path: string): void {
    this.router.navigateByUrl(path);
  }

  ccStatusClass(status: string): string {
    switch (status) {
      case "approved":
      case "completed":
        return "label-success";
      case "pending_approval":
      case "executing":
        return "label-warning";
      case "rejected":
      case "completed_with_errors":
        return "label-danger";
      default:
        return "label-info";
    }
  }

  taskStatusClass(status: string): string {
    switch (status) {
      case "completed":
      case "approved":
        return "label-success";
      case "pending":
      case "running":
        return "label-warning";
      case "failed":
        return "label-danger";
      case "in_change_control":
        return "label-info";
      default:
        return "";
    }
  }
}
