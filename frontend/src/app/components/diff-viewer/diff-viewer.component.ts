import { NgClass } from "@angular/common";
import { Component, input, model } from "@angular/core";
import { TranslatePipe } from "@ngx-translate/core";
import { DiffRow, DiffStats } from "../../models/api.models";

@Component({
  selector: "app-diff-viewer",
  standalone: true,
  imports: [NgClass, TranslatePipe],
  templateUrl: "./diff-viewer.component.html",
  styleUrl: "./diff-viewer.component.scss",
})
export class DiffViewerComponent {
  title = input("");
  leftLabel = input("");
  rightLabel = input("");
  unifiedDiff = input("");
  rows = input<DiffRow[]>([]);
  stats = input<DiffStats | null>(null);
  viewMode = model<"side-by-side" | "unified">("side-by-side");

  get unifiedLines(): string[] {
    const diff = this.unifiedDiff();
    return diff ? diff.split("\n") : [];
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
