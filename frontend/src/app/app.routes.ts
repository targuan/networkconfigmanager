import { Routes } from "@angular/router";
import { authGuard } from "./guards/auth.guard";
import { LoginComponent } from "./pages/login/login.component";
import { DashboardComponent } from "./pages/dashboard/dashboard.component";
import { DevicesComponent } from "./pages/devices/devices.component";
import { DeviceDetailComponent } from "./pages/devices/device-detail.component";
import { ConfigletsComponent } from "./pages/configlets/configlets.component";
import { ConfigletDetailComponent } from "./pages/configlets/configlet-detail.component";
import { TasksComponent } from "./pages/tasks/tasks.component";
import { TaskDetailComponent } from "./pages/tasks/task-detail.component";
import { ChangeControlsComponent } from "./pages/change-controls/change-controls.component";
import { ChangeControlDetailComponent } from "./pages/change-controls/change-control-detail.component";

export const routes: Routes = [
  { path: "login", component: LoginComponent },
  { path: "", pathMatch: "full", redirectTo: "dashboard" },
  {
    path: "dashboard",
    component: DashboardComponent,
    canActivate: [authGuard],
  },
  { path: "devices", component: DevicesComponent, canActivate: [authGuard] },
  {
    path: "devices/:id",
    component: DeviceDetailComponent,
    canActivate: [authGuard],
  },
  {
    path: "configlets",
    component: ConfigletsComponent,
    canActivate: [authGuard],
  },
  {
    path: "configlets/new",
    component: ConfigletDetailComponent,
    canActivate: [authGuard],
  },
  {
    path: "configlets/:id",
    component: ConfigletDetailComponent,
    canActivate: [authGuard],
  },
  { path: "tasks", component: TasksComponent, canActivate: [authGuard] },
  {
    path: "tasks/:id",
    component: TaskDetailComponent,
    canActivate: [authGuard],
  },
  {
    path: "change-controls",
    component: ChangeControlsComponent,
    canActivate: [authGuard],
  },
  {
    path: "change-controls/:id",
    component: ChangeControlDetailComponent,
    canActivate: [authGuard],
  },
  { path: "**", redirectTo: "dashboard" },
];
