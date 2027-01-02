import { DatePipe, NgClass } from "@angular/common";
import { Component, inject, input } from "@angular/core";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { TaskStep } from "../../models/api.models";

@Component({
  selector: "app-task-steps",
  standalone: true,
  imports: [DatePipe, NgClass, TranslatePipe],
  templateUrl: "./task-steps.component.html",
  styleUrl: "./task-steps.component.scss",
})
export class TaskStepsComponent {
  steps = input<TaskStep[]>([]);
  private translate = inject(TranslateService);

  statusClass(status: string): string {
    switch (status) {
      case "completed":
        return "label-success";
      case "failed":
      case "cancelled":
        return "label-danger";
      case "running":
      case "waiting":
        return "label-warning";
      case "pending":
        return "label-info";
      default:
        return "";
    }
  }

  kindLabel(step: TaskStep): string {
    return this.translate.instant(
      step.kind === "wait" ? "taskStepKind.wait" : "taskStepKind.action",
    );
  }

  waitLabel(step: TaskStep): string {
    return this.translate.instant(
      step.wait_condition === "device_reachable"
        ? "taskStepWait.deviceReachable"
        : "taskStepWait.time",
    );
  }
}
