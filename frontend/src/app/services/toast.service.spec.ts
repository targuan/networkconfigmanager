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

  it("devrait afficher un message de succès", () => {
    service.success("Opération réussie");

    expect(service.toast()).toEqual({
      text: "Opération réussie",
      type: "success",
    });
  });

  it("devrait afficher un message d erreur avec type danger", () => {
    service.error("Erreur critique");

    expect(service.toast()).toEqual({
      text: "Erreur critique",
      type: "danger",
    });
  });

  it("devrait effacer le toast après 5 secondes", () => {
    service.success("Temporaire");
    expect(service.toast()).not.toBeNull();

    vi.advanceTimersByTime(5000);

    expect(service.toast()).toBeNull();
  });

  it("devrait effacer le toast manuellement", () => {
    service.show("Info", "info");
    service.clear();

    expect(service.toast()).toBeNull();
  });
});
