import { Component, OnInit, inject, signal } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, plusIcon } from "@clr/angular/icon";
import { TranslatePipe } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { AuthService } from "../../services/auth.service";
import { Configlet } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-configlets",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./configlets.component.html",
})
export class ConfigletsComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(plusIcon);
  }
  configlets = signal<Configlet[]>([]);
  loading = signal(true);
  search = "";
  page = 1;
  totalCount = signal(0);
  hasNext = signal(false);
  hasPrevious = signal(false);

  private api = inject(ApiService);
  private auth = inject(AuthService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  get canEdit(): boolean {
    return Boolean(this.auth.currentUser()?.can_edit_config);
  }

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.search = qp.get("search") || "";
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
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
  }

  load(): void {
    this.loading.set(true);
    this.api.getConfiglets(undefined, this.page, this.search).subscribe({
      next: (res) => {
        this.configlets.set(res.results);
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

  openDetail(c: Configlet): void {
    this.router.navigate(["/configlets", c.id]);
  }

  startCreate(): void {
    this.router.navigate(["/configlets/new"]);
  }
}
