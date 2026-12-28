import { TestBed } from "@angular/core/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastService } from "./toast.service";

describe("ToastService", () => {
  let service: ToastService;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({});
    service = TestBed.inject(ToastService);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("should display a success message", () => {
    service.success("Operation successful");

    expect(service.toast()).toEqual({
      text: "Operation successful",
      type: "success",
    });
  });

  it("should display an error message with danger type", () => {
    service.error("Critical error");

    expect(service.toast()).toEqual({ text: "Critical error", type: "danger" });
  });

  it("should clear the toast after 5 seconds", () => {
    service.success("Temporary");
    expect(service.toast()).not.toBeNull();

    vi.advanceTimersByTime(5000);

    expect(service.toast()).toBeNull();
  });

  it("should clear the toast manually", () => {
    service.show("Info", "info");
    service.clear();

    expect(service.toast()).toBeNull();
  });
});
