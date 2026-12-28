import { Component, CUSTOM_ELEMENTS_SCHEMA, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { AuthService } from "../../services/auth.service";

@Component({
  selector: "app-login",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./login.component.html",
  styleUrl: "./login.component.scss",
})
export class LoginComponent {
  username = "";
  password = "";
  loading = false;
  error = "";

  private auth = inject(AuthService);
  private router = inject(Router);

  fill(u: string, p: string): void {
    this.username = u;
    this.password = p;
    this.error = "";
  }

  submit(): void {
    if (!this.username || !this.password) return;
    this.loading = true;
    this.error = "";
    this.auth.login(this.username, this.password).subscribe({
      next: () => {
        this.loading = false;
        this.router.navigate(["/dashboard"]);
      },
      error: (err) => {
        this.loading = false;
        this.error =
          err?.error?.detail ||
          "Identifiants invalides. Vérifiez votre compte.";
      },
    });
  }
}
