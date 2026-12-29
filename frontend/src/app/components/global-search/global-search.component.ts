import {
  ChangeDetectorRef,
  Component,
  ElementRef,
  HostListener,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import {
  Subject,
  debounceTime,
  distinctUntilChanged,
  of,
  switchMap,
} from "rxjs";
import { TranslatePipe } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { SearchResponse, SearchType } from "../../models/api.models";

@Component({
  selector: "app-global-search",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, TranslatePipe],
  templateUrl: "./global-search.component.html",
  styleUrl: "./global-search.component.scss",
})
export class GlobalSearchComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  term = "";
  loading = false;
  opened = false;
  results: SearchResponse | null = null;

  private termSubject = new Subject<string>();
  private api = inject(ApiService);
  private router = inject(Router);
  private elementRef = inject(ElementRef);

  ngOnInit(): void {
    this.termSubject
      .pipe(
        debounceTime(300),
        distinctUntilChanged(),
        switchMap((term) => {
          if (term.trim().length < 2) {
            this.loading = false;
            this.results = null;
            return of(null);
          }
          this.loading = true;
          return this.api.search(term, undefined, 1, 5);
        }),
      )
      .subscribe((res) => {
        this.cdr.markForCheck();
        this.loading = false;
        this.results = res;
      });
  }

  onTermChange(): void {
    this.opened = true;
    this.termSubject.next(this.term);
  }

  get hasResults(): boolean {
    return Boolean(this.results?.groups.some((g) => g.results.length > 0));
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

  go(link: unknown[]): void {
    this.close();
    this.router.navigate(link);
  }

  viewAllResults(): void {
    const q = this.term;
    this.close();
    this.router.navigate(["/search"], { queryParams: { q } });
  }

  private close(): void {
    this.term = "";
    this.opened = false;
    this.results = null;
  }

  @HostListener("document:click", ["$event"])
  onDocumentClick(event: Event): void {
    if (!this.elementRef.nativeElement.contains(event.target)) {
      this.opened = false;
    }
  }
}
