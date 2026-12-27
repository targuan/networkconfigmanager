import { Injectable } from "@angular/core";
import { Subject } from "rxjs";

export interface ToastMessage {
  type: "success" | "danger" | "info" | "warning";
  text: string;
}

@Injectable({ providedIn: "root" })
export class ToastService {
  private toastSubject = new Subject<ToastMessage | null>();
  toast$ = this.toastSubject.asObservable();
  private timer?: ReturnType<typeof setTimeout>;

  show(
    text: string,
    type: ToastMessage["type"] = "info",
    durationMs = 4500,
  ): void {
    this.toastSubject.next({ text, type });
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => this.toastSubject.next(null), durationMs);
  }

  success(text: string): void {
    this.show(text, "success");
  }

  error(text: string): void {
    this.show(text, "danger", 6500);
  }

  clear(): void {
    if (this.timer) clearTimeout(this.timer);
    this.toastSubject.next(null);
  }
}
