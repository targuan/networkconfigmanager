import { Component, OnInit, inject, signal } from "@angular/core";
import { DatePipe, NgClass } from "@angular/common";
import { ClrAlertModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, refreshIcon } from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { ToastService } from "../../services/toast.service";
import {
  CeleryOverview,
  CeleryTask,
  CeleryTaskState,
  CeleryWorker,
} from "../../models/api.models";

@Component({
  selector: "app-celery",
  standalone: true,
  imports: [DatePipe, NgClass, ClrAlertModule, ClrIcon, TranslatePipe],
  templateUrl: "./celery.component.html",
})
export class CeleryComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(refreshIcon);
  }

  workers = signal<CeleryWorker[]>([]);
  tasks = signal<CeleryTask[]>([]);
  loading = signal(true);
  available = signal(true);
  error = signal("");
  warnings = signal<string[]>([]);

  private api = inject(ApiService);
  private toast = inject(ToastService);
  private translate = inject(TranslateService);

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set("");
    this.api.getCeleryOverview().subscribe({
      next: (res: CeleryOverview) => {
        this.workers.set(res.workers);
        this.tasks.set(res.tasks);
        this.available.set(res.available);
        this.error.set(
          !res.available
            ? this.translate.instant("celery.unavailable")
            : res.error || "",
        );
        this.warnings.set(res.warnings || []);
        this.loading.set(false);
      },
      error: () => {
        this.workers.set([]);
        this.tasks.set([]);
        this.warnings.set([]);
        this.available.set(false);
        this.error.set(this.translate.instant("celery.loadError"));
        this.loading.set(false);
        this.toast.error(this.translate.instant("celery.loadError"));
      },
    });
  }

  workerStatusClass(status: string): string {
    return status === "online" ? "label-success" : "label-warning";
  }

  taskStateClass(state: CeleryTaskState): string {
    switch (state) {
      case "active":
        return "label-info";
      case "reserved":
        return "label-warning";
      default:
        return "label-purple";
    }
  }
}
