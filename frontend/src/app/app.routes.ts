import { Routes } from "@angular/router";
import { adminGuard } from "./guards/admin.guard";
import { authGuard } from "./guards/auth.guard";

export const routes: Routes = [
  {
    path: "login",
    loadComponent: () =>
      import("./pages/login/login.component").then((m) => m.LoginComponent),
  },
  { path: "", pathMatch: "full", redirectTo: "dashboard" },
  {
    path: "dashboard",
    loadComponent: () =>
      import("./pages/dashboard/dashboard.component").then(
        (m) => m.DashboardComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "devices",
    loadComponent: () =>
      import("./pages/devices/devices.component").then(
        (m) => m.DevicesComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "devices/:id",
    loadComponent: () =>
      import("./pages/devices/device-detail.component").then(
        (m) => m.DeviceDetailComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "configlets",
    loadComponent: () =>
      import("./pages/configlets/configlets.component").then(
        (m) => m.ConfigletsComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "configlets/new",
    loadComponent: () =>
      import("./pages/configlets/configlet-detail.component").then(
        (m) => m.ConfigletDetailComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "configlets/:id",
    loadComponent: () =>
      import("./pages/configlets/configlet-detail.component").then(
        (m) => m.ConfigletDetailComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "tasks",
    loadComponent: () =>
      import("./pages/tasks/tasks.component").then((m) => m.TasksComponent),
    canActivate: [authGuard],
  },
  {
    path: "tasks/:id",
    loadComponent: () =>
      import("./pages/tasks/task-detail.component").then(
        (m) => m.TaskDetailComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "change-controls",
    loadComponent: () =>
      import("./pages/change-controls/change-controls.component").then(
        (m) => m.ChangeControlsComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "change-controls/:id",
    loadComponent: () =>
      import("./pages/change-controls/change-control-detail.component").then(
        (m) => m.ChangeControlDetailComponent,
      ),
    canActivate: [authGuard],
  },
  {
    path: "users",
    loadComponent: () =>
      import("./pages/users/users.component").then((m) => m.UsersComponent),
    canActivate: [authGuard, adminGuard],
  },
  {
    path: "search",
    loadComponent: () =>
      import("./pages/search/search.component").then((m) => m.SearchComponent),
    canActivate: [authGuard],
  },
  { path: "**", redirectTo: "dashboard" },
];
