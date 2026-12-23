import { Component, CUSTOM_ELEMENTS_SCHEMA, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { AuthService } from './services/auth.service';
import { ToastMessage, ToastService } from './services/toast.service';
import { User } from './models/api.models';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    @if (!isLoginRoute() && auth.isAuthenticated) {
      <clr-main-container>
        <clr-header class="header-6">
          <div class="branding">
            <a routerLink="/dashboard" class="nav-link">
              <cds-icon shape="cloud-network" size="24"></cds-icon>
              <span class="title">NetCVP <span class="muted small" style="color:#94a3b8;font-weight:400;">Config Manager</span></span>
            </a>
          </div>
          <div class="header-nav">
            <a routerLink="/dashboard" routerLinkActive="active" class="nav-link nav-text">Vue d'ensemble</a>
            <a routerLink="/devices" routerLinkActive="active" class="nav-link nav-text">Équipements</a>
            <a routerLink="/configlets" routerLinkActive="active" class="nav-link nav-text">Configlets</a>
            <a routerLink="/tasks" routerLinkActive="active" class="nav-link nav-text">Tâches</a>
            <a routerLink="/change-controls" routerLinkActive="active" class="nav-link nav-text">Change Controls</a>
          </div>
          <div class="header-actions">
            @if (user) {
              <clr-dropdown>
                <button class="nav-text" clrDropdownTrigger type="button" style="color:#e2e8f0;background:transparent;border:none;cursor:pointer;display:flex;align-items:center;gap:0.4rem;padding:0 0.75rem;">
                  <cds-icon shape="user" size="18"></cds-icon>
                  <span>{{ user.username }}</span>
                  <span class="label" [ngClass]="roleBadgeClass(user.role)" style="margin:0;">{{ user.role_display }}</span>
                </button>
                <clr-dropdown-menu *clrIfOpen clrPosition="bottom-right">
                  <div class="dropdown-header">{{ user.first_name }} {{ user.last_name }}</div>
                  <div class="dropdown-item" style="pointer-events:none;color:#64748b;font-size:0.72rem;">
                    Rôle : {{ user.role_display }}
                  </div>
                  <div class="dropdown-divider"></div>
                  <button type="button" clrDropdownItem (click)="logout()">
                    <cds-icon shape="logout" size="14"></cds-icon> Se déconnecter
                  </button>
                </clr-dropdown-menu>
              </clr-dropdown>
            }
          </div>
        </clr-header>

        <div class="content-container">
          <clr-vertical-nav [clrVerticalNavCollapsible]="true" [(clrVerticalNavCollapsed)]="navCollapsed">
            <a clrVerticalNavLink routerLink="/dashboard" routerLinkActive="active">
              <cds-icon clrVerticalNavIcon shape="dashboard"></cds-icon>
              Vue d'ensemble
            </a>
            <a clrVerticalNavLink routerLink="/devices" routerLinkActive="active">
              <cds-icon clrVerticalNavIcon shape="switch"></cds-icon>
              Équipements
            </a>
            <a clrVerticalNavLink routerLink="/configlets" routerLinkActive="active">
              <cds-icon clrVerticalNavIcon shape="code"></cds-icon>
              Configlets
            </a>
            <div class="nav-divider"></div>
            <a clrVerticalNavLink routerLink="/tasks" routerLinkActive="active">
              <cds-icon clrVerticalNavIcon shape="tasks"></cds-icon>
              Tâches &amp; Diffs
            </a>
            <a clrVerticalNavLink routerLink="/change-controls" routerLinkActive="active">
              <cds-icon clrVerticalNavIcon shape="shield-check"></cds-icon>
              Change Controls
            </a>
          </clr-vertical-nav>

          <main class="content-area">
            <router-outlet></router-outlet>
          </main>
        </div>
      </clr-main-container>
    } @else {
      <router-outlet></router-outlet>
    }

    @if (toast) {
      <div class="toast-banner">
        <clr-alert [clrAlertType]="toast.type" [clrAlertClosable]="true" (clrAlertClosedChange)="toastService.clear()">
          <clr-alert-item>
            <span class="alert-text">{{ toast.text }}</span>
          </clr-alert-item>
        </clr-alert>
      </div>
    }
  `,
})
export class AppComponent implements OnInit {
  user: User | null = null;
  toast: ToastMessage | null = null;
  navCollapsed = false;

  constructor(
    public auth: AuthService,
    public toastService: ToastService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.auth.currentUser$.subscribe((u) => (this.user = u));
    this.toastService.toast$.subscribe((t) => (this.toast = t));
    if (this.auth.isAuthenticated) {
      this.auth.refreshMe().subscribe({ error: () => {} });
    }
  }

  isLoginRoute(): boolean {
    return this.router.url.startsWith('/login');
  }

  roleBadgeClass(role: string): string {
    if (role === 'admin') return 'label-purple';
    if (role === 'approver') return 'label-success';
    return 'label-info';
  }

  logout(): void {
    this.auth.logout();
  }
}
