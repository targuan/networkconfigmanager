import { Component, CUSTOM_ELEMENTS_SCHEMA } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ClarityModule } from '@clr/angular';
import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  template: `
    <div class="login-wrapper">
      <form class="login" (ngSubmit)="submit()">
        <div class="login-header">
          <div class="logo">
            <cds-icon shape="cloud-network" size="36"></cds-icon>
            <span>NetCVP</span>
          </div>
          <div class="subtitle">Gestion de configuration réseau · EOS · IOS · IOS XE</div>
        </div>

        <div class="login-group">
          <clr-input-container>
            <label>Identifiant</label>
            <input
              clrInput
              type="text"
              name="username"
              [(ngModel)]="username"
              placeholder="operateur"
              required
              autocomplete="username"
            />
          </clr-input-container>

          <clr-password-container>
            <label>Mot de passe</label>
            <input
              clrPassword
              name="password"
              [(ngModel)]="password"
              placeholder="••••••••"
              required
              autocomplete="current-password"
            />
          </clr-password-container>

          @if (error) {
            <div class="error active">{{ error }}</div>
          }

          <button type="submit" class="btn btn-primary" [disabled]="loading">
            {{ loading ? 'Connexion...' : 'Se connecter' }}
          </button>

          <div class="demo-accounts">
            <div class="demo-title">Comptes de démonstration (RBAC / Séparation des tâches) :</div>
            <div class="flex-row" style="margin-top:0.4rem;">
              <button type="button" class="btn btn-sm btn-outline" (click)="fill('operateur', 'operateur123')">
                Opérateur
              </button>
              <button type="button" class="btn btn-sm btn-outline" (click)="fill('approbateur', 'approbateur123')">
                Approbateur
              </button>
              <button type="button" class="btn btn-sm btn-outline" (click)="fill('admin', 'admin123')">
                Admin
              </button>
            </div>
          </div>
        </div>
      </form>
    </div>
  `,
  styles: [`
    .login-wrapper {
      min-height: 100vh;
      background: linear-gradient(135deg, #0f1c28 0%, #1a3347 55%, #0c4a6e 100%);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 1.5rem;
    }
    .login-wrapper .login {
      background: #ffffff;
      border-radius: 6px;
      padding: 2rem 2.25rem;
      min-height: auto;
      width: 100%;
      max-width: 440px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
      display: block;
    }
    .login-header {
      margin-bottom: 1.25rem;
    }
    .logo {
      display: flex;
      align-items: center;
      gap: 0.6rem;
      font-size: 1.65rem;
      font-weight: 700;
      color: #0f2537;
    }
    .subtitle {
      margin-top: 0.25rem;
      font-size: 0.78rem;
      color: #5c6f7c;
    }
    .login-group {
      padding: 0;
    }
    .login-group .btn-primary {
      width: 100%;
      margin-top: 1.15rem;
    }
    .error {
      margin-top: 0.75rem;
      background: #fdecec;
      color: #991b1b;
      padding: 0.5rem 0.75rem;
      border-radius: 4px;
      font-size: 0.75rem;
    }
    .demo-accounts {
      margin-top: 1.25rem;
      padding-top: 1rem;
      border-top: 1px solid #e2e8f0;
    }
    .demo-title {
      font-size: 0.7rem;
      color: #64748b;
    }
  `],
})
export class LoginComponent {
  username = '';
  password = '';
  loading = false;
  error = '';

  constructor(private auth: AuthService, private router: Router) {}

  fill(u: string, p: string): void {
    this.username = u;
    this.password = p;
    this.error = '';
  }

  submit(): void {
    if (!this.username || !this.password) return;
    this.loading = true;
    this.error = '';
    this.auth.login(this.username, this.password).subscribe({
      next: () => {
        this.loading = false;
        this.router.navigate(['/dashboard']);
      },
      error: (err) => {
        this.loading = false;
        this.error = err?.error?.detail || 'Identifiants invalides. Vérifiez votre compte.';
      },
    });
  }
}
