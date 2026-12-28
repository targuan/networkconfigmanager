import { Injectable, signal } from "@angular/core";

export interface ToastMessage {
  type: "success" | "danger" | "info" | "warning";
  text: string;
}

@Injectable({ providedIn: "root" })
export class ToastService {
  toast = signal<ToastMessage | null>(null);
  private timer?: ReturnType<typeof setTimeout>;

  show(
    text: string,
    type: ToastMessage["type"] = "info",
    durationMs = 4500,
  ): void {
    this.toast.set({ text, type });
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => this.toast.set(null), durationMs);
  }

  success(text: string): void {
    this.show(text, "success");
  }

  error(text: string): void {
    this.show(text, "danger", 6500);
  }

  clear(): void {
    if (this.timer) clearTimeout(this.timer);
    this.toast.set(null);
  }
}
