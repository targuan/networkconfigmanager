import { ChangeDetectorRef, Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { TranslatePipe } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { SearchResponse, SearchType } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

@Component({
  selector: "app-search",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    RouterLink,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./search.component.html",
  styleUrl: "./search.component.scss",
})
export class SearchComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  query = "";
  typeFilter: "" | SearchType = "";
  page = 1;
  pageSize = 20;
  loading = false;
  hasError = false;
  response: SearchResponse | null = null;

  private api = inject(ApiService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.query = qp.get("q") || "";
    const type = qp.get("type") || "";
    const knownTypes: string[] = [
      "devices",
      "configlets",
      "tasks",
      "changeControls",
    ];
    this.typeFilter = knownTypes.includes(type) ? (type as SearchType) : "";
    this.page = Number(qp.get("page")) || 1;
    if (this.query.trim().length >= 2) {
      this.load();
    }
  }

  get hasNext(): boolean {
    if (!this.response) return false;
    return this.response.groups.some(
      (g) => g.total > this.page * this.pageSize,
    );
  }

  get hasPrevious(): boolean {
    return this.page > 1;
  }

  get totalCount(): number {
    return this.response?.total ?? 0;
  }

  search(): void {
    this.page = 1;
    this.updateQueryParams();
    this.load();
  }

  onTypeChange(): void {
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
        q: this.query || null,
        type: this.typeFilter || null,
        page: this.page > 1 ? this.page : null,
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
  }

  load(): void {
    if (this.query.trim().length < 2) {
      this.response = null;
      return;
    }
    this.loading = true;
    this.hasError = false;
    const types = this.typeFilter ? [this.typeFilter] : undefined;
    this.api.search(this.query, types, this.page, this.pageSize).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.response = res;
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
        this.hasError = true;
      },
    });
  }

  groupLabel(type: SearchType): string {
    const keys: Record<SearchType, string> = {
      devices: "nav.devices",
      configlets: "nav.configlets",
      tasks: "nav.tasks",
      changeControls: "nav.changeControls",
    };
    return keys[type];
  }

  resultLink(type: SearchType, id: number): unknown[] {
    const routes: Record<SearchType, string> = {
      devices: "/devices",
      configlets: "/configlets",
      tasks: "/tasks",
      changeControls: "/change-controls",
    };
    return [routes[type], id];
  }
}
