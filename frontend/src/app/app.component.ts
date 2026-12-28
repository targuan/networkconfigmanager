import {
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  OnInit,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import {
  Router,
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
} from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { TranslatePipe } from "@ngx-translate/core";
import { AuthService } from "./services/auth.service";
import { LanguageService } from "./services/language.service";
import { ToastService } from "./services/toast.service";
import { GlobalSearchComponent } from "./components/global-search/global-search.component";

@Component({
  selector: "app-root",
  standalone: true,
  imports: [
    CommonModule,
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    ClarityModule,
    TranslatePipe,
    GlobalSearchComponent,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./app.component.html",
})
export class AppComponent implements OnInit {
  navCollapsed = false;

  auth = inject(AuthService);
  toastService = inject(ToastService);
  language = inject(LanguageService);
  private router = inject(Router);

  ngOnInit(): void {
    if (this.auth.isAuthenticated) {
      this.auth.refreshMe().subscribe({ error: () => {} });
    }
  }

  isLoginRoute(): boolean {
    return this.router.url.startsWith("/login");
  }

  roleBadgeClass(role: string): string {
    if (role === "admin") return "label-purple";
    if (role === "approver") return "label-success";
    return "label-info";
  }

  logout(): void {
    this.auth.logout();
  }
}
