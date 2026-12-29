import { Component, input } from "@angular/core";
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
  imports: [RouterLink, TranslatePipe],
  templateUrl: "./breadcrumbs.component.html",
  styleUrl: "./breadcrumbs.component.scss",
})
export class BreadcrumbsComponent {
  items = input<BreadcrumbItem[]>([]);
}
