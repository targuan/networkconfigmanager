import { ChangeDetectorRef, Component, Input, inject } from "@angular/core";
import { CommonModule } from "@angular/common";
import { RouterLink } from "@angular/router";
import { TranslatePipe } from "@ngx-translate/core";

export interface BreadcrumbItem {
  label: string;
  params?: Record<string, unknown>;
  link?: string;
}

@Component({
  selector: "app-breadcrumbs",
  standalone: true,
  imports: [CommonModule, RouterLink, TranslatePipe],
  templateUrl: "./breadcrumbs.component.html",
  styleUrl: "./breadcrumbs.component.scss",
})
export class BreadcrumbsComponent {
  private cdr = inject(ChangeDetectorRef);
  @Input() items: BreadcrumbItem[] = [];
}
