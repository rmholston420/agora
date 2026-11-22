import { createBrowserRouter } from "react-router-dom";
import { AppLayout } from "./App";
import { Rooms } from "./Rooms";
import { RoomWizard } from "./RoomWizard";
import { RoomDetail } from "./RoomDetail";
import { Activity } from "./Activity";
import { ActivationDetail } from "./ActivationDetail";
import { Agents } from "./Agents";
import { Models } from "./Models";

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
      { path: "activations/:activationId", element: <ActivationDetail /> },
      { path: "agents", element: <Agents /> },
      { path: "models", element: <Models /> },
      { path: "*", element: <div className="card">Not found.</div> },
    ],
  },
]);
