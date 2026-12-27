import { TestBed } from "@angular/core/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastMessage, ToastService } from "./toast.service";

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

  it("devrait émettre un message de succès", () => {
    const emissions: (ToastMessage | null)[] = [];
    service.toast$.subscribe((t) => emissions.push(t));

    service.success("Opération réussie");

    expect(emissions).toEqual([{ text: "Opération réussie", type: "success" }]);
  });

  it("devrait émettre un message d erreur avec type danger", () => {
    const emissions: (ToastMessage | null)[] = [];
    service.toast$.subscribe((t) => emissions.push(t));

    service.error("Erreur réseau");

    expect(emissions).toEqual([{ text: "Erreur réseau", type: "danger" }]);
  });

  it("devrait effacer le message après le délai", () => {
    const emissions: (ToastMessage | null)[] = [];
    service.toast$.subscribe((t) => emissions.push(t));

    service.show("Info", "info", 1000);
    vi.advanceTimersByTime(1000);

    expect(emissions).toEqual([{ text: "Info", type: "info" }, null]);
  });

  it("clear devrait émettre null immédiatement", () => {
    const emissions: (ToastMessage | null)[] = [];
    service.toast$.subscribe((t) => emissions.push(t));

    service.show("Info");
    service.clear();

    expect(emissions).toEqual([{ text: "Info", type: "info" }, null]);
  });
});
