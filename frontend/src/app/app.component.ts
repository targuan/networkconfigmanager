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
import { AuthService } from "./services/auth.service";
import { ToastMessage, ToastService } from "./services/toast.service";
import { User } from "./models/api.models";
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
    GlobalSearchComponent,
  ],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./app.component.html",
})
export class AppComponent implements OnInit {
  user: User | null = null;
  toast: ToastMessage | null = null;
  navCollapsed = false;

  auth = inject(AuthService);
  toastService = inject(ToastService);
  private router = inject(Router);

  ngOnInit(): void {
    this.auth.currentUser$.subscribe((u) => (this.user = u));
    this.toastService.toast$.subscribe((t) => (this.toast = t));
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
