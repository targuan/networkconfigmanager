import { ChangeDetectionStrategy, Component, Input } from "@angular/core";
import { CommonModule } from "@angular/common";
import { RouterLink } from "@angular/router";
import { TranslatePipe } from "@ngx-translate/core";

export interface BreadcrumbItem {
  label: string;
  params?: Record<string, unknown>;
  link?: string;
}

@Component({
  changeDetection: ChangeDetectionStrategy.Eager,
  selector: "app-breadcrumbs",
  standalone: true,
  imports: [CommonModule, RouterLink, TranslatePipe],
  templateUrl: "./breadcrumbs.component.html",
  styleUrl: "./breadcrumbs.component.scss",
})
export class BreadcrumbsComponent {
  @Input() items: BreadcrumbItem[] = [];
}
