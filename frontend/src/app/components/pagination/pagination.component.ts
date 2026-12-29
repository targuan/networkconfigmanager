import { Component, input, output } from "@angular/core";
import { TranslatePipe } from "@ngx-translate/core";

@Component({
  selector: "app-pagination",
  standalone: true,
  imports: [TranslatePipe],
  templateUrl: "./pagination.component.html",
  styleUrl: "./pagination.component.scss",
})
export class PaginationComponent {
  page = input(1);
  totalCount = input(0);
  hasNext = input(false);
  hasPrevious = input(false);
  pageChange = output<number>();

  previousPage(): void {
    if (this.hasPrevious() && this.page() > 1) {
      this.pageChange.emit(this.page() - 1);
    }
  }

  nextPage(): void {
    if (this.hasNext()) {
      this.pageChange.emit(this.page() + 1);
    }
  }
}
