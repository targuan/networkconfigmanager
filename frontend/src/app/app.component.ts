import { Component, OnInit, inject } from "@angular/core";
import { NgClass } from "@angular/common";
import {
  Router,
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
} from "@angular/router";
import {
  ClrAlertModule,
  ClrDropdownModule,
  ClrIfOpen,
  ClrLayoutModule,
  ClrVerticalNavModule,
} from "@clr/angular";
import {
  ClarityIcons,
  ClrIcon,
  angleIcon,
  cloudNetworkIcon,
  dashboardIcon,
  languageIcon,
  logoutIcon,
  shieldCheckIcon,
  switchIcon,
  tasksIcon,
  userIcon,
  usersIcon,
} from "@clr/angular/icon";
import { TranslatePipe } from "@ngx-translate/core";
import { AuthService } from "./services/auth.service";
import { LanguageService } from "./services/language.service";
import { ToastService } from "./services/toast.service";
import { GlobalSearchComponent } from "./components/global-search/global-search.component";

@Component({
  selector: "app-root",
  standalone: true,
  imports: [
    NgClass,
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    ClrAlertModule,
    ClrLayoutModule,
    ClrDropdownModule,
    ClrVerticalNavModule,
    ClrIfOpen,
    ClrIcon,
    TranslatePipe,
    GlobalSearchComponent,
  ],
  templateUrl: "./app.component.html",
})
export class AppComponent implements OnInit {
  constructor() {
    ClarityIcons.addIcons(
      angleIcon,
      cloudNetworkIcon,
      dashboardIcon,
      languageIcon,
      logoutIcon,
      shieldCheckIcon,
      switchIcon,
      tasksIcon,
      userIcon,
      usersIcon,
    );
  }
  navCollapsed = false;

  auth = inject(AuthService);
  toastService = inject(ToastService);
  language = inject(LanguageService);
  private router = inject(Router);

  ngOnInit(): void {
    if (this.auth.isAuthenticated) {
      this.auth.refreshMe().subscribe({
        error: () => {
          // Current user stays as-is; manual refresh remains available.
        },
      });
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
