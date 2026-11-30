import { createBrowserRouter } from "react-router-dom";
import { AppLayout } from "./App";
import { Rooms } from "./Rooms";
import { RoomWizard } from "./RoomWizard";
import { RoomDetail } from "./RoomDetail";
import { Activity } from "./Activity";
import { ActivationDetail } from "./ActivationDetail";
import { Agents } from "./Agents";
import { AgentDetail } from "./AgentDetail";
import { Models } from "./Models";
import { SystemSettings } from "./SystemSettings";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    children: [
      { index: true, element: <Rooms /> },
      { path: "rooms/new", element: <RoomWizard /> },
      { path: "rooms/:roomId", element: <RoomDetail /> },
      { path: "rooms/:roomId/forum", element: <RoomDetail /> },
      { path: "rooms/:roomId/activity", element: <Activity /> },
      // SDX S3 (T3.6): the interaction graph — deep-links into the RoomDetail
      // surface that renders it (the component is mounted for forum rooms).
      { path: "rooms/:roomId/dynamics", element: <RoomDetail /> },
      // §17.1 aliases: the consolidated RoomDetail renders Evidence (claim
      // ledger) and Notebook (synthesis) inline; these routes deep-link there.
      { path: "rooms/:roomId/evidence", element: <RoomDetail /> },
      { path: "rooms/:roomId/notebook", element: <RoomDetail /> },
      { path: "activations/:activationId", element: <ActivationDetail /> },
      { path: "agents", element: <Agents /> },
      { path: "agents/:agentId", element: <AgentDetail /> },
      { path: "models", element: <Models /> },
      // §17.1: /settings/models is the Models surface; /settings/system is
      // the system (build/GPU/hold) surface.
      { path: "settings/models", element: <Models /> },
      { path: "settings/system", element: <SystemSettings /> },
      { path: "*", element: <div className="card">Not found.</div> },
    ],
  },
]);
