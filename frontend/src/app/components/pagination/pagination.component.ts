import {
  ChangeDetectorRef,
  Component,
  EventEmitter,
  Input,
  Output,
  inject,
} from "@angular/core";
import { CommonModule } from "@angular/common";
import { TranslatePipe } from "@ngx-translate/core";

@Component({
  selector: "app-pagination",
  standalone: true,
  imports: [CommonModule, TranslatePipe],
  templateUrl: "./pagination.component.html",
  styleUrl: "./pagination.component.scss",
})
export class PaginationComponent {
  private cdr = inject(ChangeDetectorRef);
  @Input() page = 1;
  @Input() totalCount = 0;
  @Input() hasNext = false;
  @Input() hasPrevious = false;
  @Output() pageChange = new EventEmitter<number>();

  previousPage(): void {
    if (this.hasPrevious && this.page > 1) {
      this.pageChange.emit(this.page - 1);
    }
  }

  nextPage(): void {
    if (this.hasNext) {
      this.pageChange.emit(this.page + 1);
    }
  }
}
