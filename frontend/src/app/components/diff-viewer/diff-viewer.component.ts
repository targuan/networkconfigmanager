import { ChangeDetectionStrategy, Component, Input } from "@angular/core";
import { CommonModule } from "@angular/common";
import { TranslatePipe } from "@ngx-translate/core";
import { DiffRow, DiffStats } from "../../models/api.models";

@Component({
  changeDetection: ChangeDetectionStrategy.Eager,
  selector: "app-diff-viewer",
  standalone: true,
  imports: [CommonModule, TranslatePipe],
  templateUrl: "./diff-viewer.component.html",
  styleUrl: "./diff-viewer.component.scss",
})
export class DiffViewerComponent {
  @Input() title = "";
  @Input() leftLabel = "";
  @Input() rightLabel = "";
  @Input() unifiedDiff = "";
  @Input() rows: DiffRow[] = [];
  @Input() stats: DiffStats | null = null;
  @Input() viewMode: "side-by-side" | "unified" = "side-by-side";

  get unifiedLines(): string[] {
    return this.unifiedDiff ? this.unifiedDiff.split("\n") : [];
  }

  leftNumClass(type: DiffRow["type"]): string {
    return type === "delete" || type === "replace" ? "num-del" : "";
  }

  leftCodeClass(type: DiffRow["type"]): string {
    return type === "delete" || type === "replace" ? "cell-del" : "";
  }

  rightNumClass(type: DiffRow["type"]): string {
    return type === "insert" || type === "replace" ? "num-add" : "";
  }

  rightCodeClass(type: DiffRow["type"]): string {
    return type === "insert" || type === "replace" ? "cell-add" : "";
  }

  unifiedLineClass(line: string): string {
    if (line.startsWith("+++") || line.startsWith("---")) return "u-meta";
    if (line.startsWith("@@")) return "u-hunk";
    if (line.startsWith("+")) return "u-add";
    if (line.startsWith("-")) return "u-del";
    return "";
  }
}
