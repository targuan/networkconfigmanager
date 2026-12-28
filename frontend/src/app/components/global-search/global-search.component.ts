import {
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
  forkJoin,
  of,
  switchMap,
} from "rxjs";
import { TranslatePipe } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";

interface SearchResults {
  devices: { id: number; hostname: string }[];
  configlets: { id: number; name: string }[];
  tasks: { id: number; device_hostname: string }[];
  changeControls: { id: number; title: string }[];
}

@Component({
  selector: "app-global-search",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, TranslatePipe],
  templateUrl: "./global-search.component.html",
  styleUrl: "./global-search.component.scss",
})
export class GlobalSearchComponent implements OnInit {
  term = "";
  loading = false;
  opened = false;
  results: SearchResults = {
    devices: [],
    configlets: [],
    tasks: [],
    changeControls: [],
  };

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
            this.resetResults();
            return of(null);
          }
          this.loading = true;
          return forkJoin({
            devices: this.api.getDevices({ search: term }),
            configlets: this.api.getConfiglets(undefined, undefined, term),
            tasks: this.api.getTasks({ search: term }),
            changeControls: this.api.getChangeControls(
              undefined,
              undefined,
              term,
            ),
          });
        }),
      )
      .subscribe((res) => {
        this.loading = false;
        if (res) {
          this.results = {
            devices: res.devices.results.slice(0, 5),
            configlets: res.configlets.results.slice(0, 5),
            tasks: res.tasks.results.slice(0, 5),
            changeControls: res.changeControls.results.slice(0, 5),
          };
        } else {
          this.resetResults();
        }
      });
  }

  onTermChange(): void {
    this.opened = true;
    this.termSubject.next(this.term);
  }

  private resetResults(): void {
    this.results = {
      devices: [],
      configlets: [],
      tasks: [],
      changeControls: [],
    };
  }

  get hasResults(): boolean {
    return (
      this.results.devices.length +
        this.results.configlets.length +
        this.results.tasks.length +
        this.results.changeControls.length >
      0
    );
  }

  go(link: unknown[]): void {
    this.term = "";
    this.opened = false;
    this.resetResults();
    this.router.navigate(link);
  }

  @HostListener("document:click", ["$event"])
  onDocumentClick(event: Event): void {
    if (!this.elementRef.nativeElement.contains(event.target)) {
      this.opened = false;
    }
  }
}
