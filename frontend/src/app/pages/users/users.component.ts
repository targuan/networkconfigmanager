import { ChangeDetectorRef, Component, OnInit, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { FormsModule } from "@angular/forms";
import { ActivatedRoute, Router } from "@angular/router";
import { ClarityModule } from "@clr/angular";
import { ClarityIcons, ClrIcon, pencilIcon, plusIcon } from "@clr/angular/icon";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { ApiService } from "../../services/api.service";
import { ToastService } from "../../services/toast.service";
import { Role, User, UserFormPayload, UserRole } from "../../models/api.models";
import { PaginationComponent } from "../../components/pagination/pagination.component";

interface UserForm {
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  roles: UserRole[];
  is_active: boolean;
}

@Component({
  selector: "app-users",
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ClarityModule,
    ClrIcon,
    PaginationComponent,
    TranslatePipe,
  ],
  templateUrl: "./users.component.html",
})
export class UsersComponent implements OnInit {
  private cdr = inject(ChangeDetectorRef);
  constructor() {
    ClarityIcons.addIcons(pencilIcon, plusIcon);
  }
  users: User[] = [];
  roles: Role[] = [];
  loading = true;
  saving = false;

  search = "";
  page = 1;
  totalCount = 0;
  hasNext = false;
  hasPrevious = false;

  modalOpen = false;
  editingUser: User | null = null;
  form: UserForm = this.defaultForm();

  private api = inject(ApiService);
  private toast = inject(ToastService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private translate = inject(TranslateService);

  ngOnInit(): void {
    const qp = this.route.snapshot.queryParamMap;
    this.page = Number(qp.get("page")) || 1;
    this.search = qp.get("search") || "";
    this.load();
    this.api.getRoles().subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.roles = res;
      },
      error: () => {
        this.cdr.markForCheck();
      },
    });
  }

  applyFilters(): void {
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
        page: this.page > 1 ? this.page : null,
        search: this.search || null,
      },
      queryParamsHandling: "merge",
      replaceUrl: true,
    });
  }

  load(): void {
    this.loading = true;
    this.api.getUsers(this.page, this.search).subscribe({
      next: (res) => {
        this.cdr.markForCheck();
        this.users = res.results;
        this.totalCount = res.count;
        this.hasNext = Boolean(res.next);
        this.hasPrevious = Boolean(res.previous);
        this.loading = false;
      },
      error: () => {
        this.cdr.markForCheck();
        this.loading = false;
      },
    });
  }

  private defaultForm(): UserForm {
    return {
      username: "",
      email: "",
      first_name: "",
      last_name: "",
      password: "",
      roles: [],
      is_active: true,
    };
  }

  openCreateModal(): void {
    this.editingUser = null;
    this.form = this.defaultForm();
    this.modalOpen = true;
  }

  openEditModal(user: User): void {
    this.editingUser = user;
    this.form = {
      username: user.username,
      email: user.email,
      first_name: user.first_name,
      last_name: user.last_name,
      password: "",
      roles: [...user.roles],
      is_active: user.is_active,
    };
    this.modalOpen = true;
  }

  toggleRole(role: UserRole): void {
    if (this.form.roles.includes(role)) {
      this.form.roles = this.form.roles.filter((r) => r !== role);
    } else {
      this.form.roles = [...this.form.roles, role];
    }
  }

  saveUser(): void {
    const creating = !this.editingUser;
    if (creating && (!this.form.username || !this.form.password)) {
      this.toast.error(this.translate.instant("users.requiredFields"));
      return;
    }
    if (this.form.password && this.form.password.length < 6) {
      this.toast.error(this.translate.instant("users.passwordTooShort"));
      return;
    }
    const payload: UserFormPayload = {
      email: this.form.email,
      first_name: this.form.first_name,
      last_name: this.form.last_name,
      roles: this.form.roles,
      is_active: this.form.is_active,
    };
    if (creating) {
      payload.username = this.form.username;
    }
    if (this.form.password) {
      payload.password = this.form.password;
    }
    this.saving = true;
    const request = creating
      ? this.api.createUser(payload)
      : this.api.updateUser(this.editingUser!.id, payload);
    request.subscribe({
      next: () => {
        this.cdr.markForCheck();
        this.saving = false;
        this.modalOpen = false;
        this.toast.success(
          this.translate.instant(creating ? "users.created" : "users.updated"),
        );
        this.load();
      },
      error: (err) => {
        this.cdr.markForCheck();
        this.saving = false;
        this.toast.error(
          err?.error?.detail || this.translate.instant("users.saveError"),
        );
      },
    });
  }

  roleBadgeClass(role: string): string {
    if (role === "admin") return "label-purple";
    if (role === "approver") return "label-success";
    return "label-info";
  }
}
