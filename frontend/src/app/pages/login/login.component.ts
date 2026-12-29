import {
  ChangeDetectorRef,
  Component,
  CUSTOM_ELEMENTS_SCHEMA,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, cloudNetworkIcon } from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { AuthService } from "../../services/auth.service";

@Component({
  selector: "app-login",
  standalone: true,
  imports: [CommonModule, FormsModule, ClarityModule, ClrIcon, TranslatePipe],
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  templateUrl: "./login.component.html",
  styleUrl: "./login.component.scss",
})
export class LoginComponent {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(cloudNetworkIcon);
  }
  username = "";
  password = "";
  loading = false;
  error = "";

  private auth = inject(AuthService);
  private router = inject(Router);
  private translate = inject(TranslateService);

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
        this.cdr.markForCheck();
        this.loading = false;
        this.router.navigate(["/dashboard"]);
      },
      error: (err) => {
        this.cdr.markForCheck();
        this.loading = false;
        this.error =
          err?.error?.detail ||
          this.translate.instant("login.invalidCredentials");
      },
    });
  }
}
