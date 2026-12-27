import { provideHttpClient } from "@angular/common/http";
import {
  HttpTestingController,
  provideHttpClientTesting,
} from "@angular/common/http/testing";
import { TestBed } from "@angular/core/testing";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { PaginatedResponse } from "../models/api.models";
import { ApiService } from "./api.service";
import { Device } from "../models/api.models";

describe("ApiService", () => {
  let service: ApiService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ApiService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it("getDevices devrait retourner une réponse paginée avec les filtres en query params", () => {
    const mockResponse: PaginatedResponse<Device> = {
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 1,
          hostname: "LEAF-01",
          management_ip: "10.0.0.1",
          platform: "eos",
          platform_display: "Arista EOS",
          status: "in_sync",
          status_display: "Conforme",
        } as Device,
      ],
    };

    let actual: PaginatedResponse<Device> | undefined;
    service
      .getDevices({ page: 2, status: "in_sync" })
      .subscribe((res) => (actual = res));

    const req = httpMock.expectOne((r) => r.url === "/api/devices/");
    expect(req.request.method).toBe("GET");
    expect(req.request.params.get("page")).toBe("2");
    expect(req.request.params.get("status")).toBe("in_sync");
    req.flush(mockResponse);

    expect(actual).toEqual(mockResponse);
    expect(actual?.results.length).toBe(1);
  });

  it("getTasks devrait omettre les filtres vides", () => {
    service.getTasks({ status: "", page: 1 }).subscribe();

    const req = httpMock.expectOne((r) => r.url === "/api/tasks/");
    expect(req.request.params.get("status")).toBeNull();
    expect(req.request.params.get("page")).toBe("1");
    req.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it("getConfiglets devrait passer platform, page et search", () => {
    service.getConfiglets("eos", 3, "vlan").subscribe();

    const req = httpMock.expectOne((r) => r.url === "/api/configlets/");
    expect(req.request.params.get("platform")).toBe("eos");
    expect(req.request.params.get("page")).toBe("3");
    expect(req.request.params.get("search")).toBe("vlan");
    req.flush({ count: 0, next: null, previous: null, results: [] });
  });
});
