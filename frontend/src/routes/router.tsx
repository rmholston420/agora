import { createBrowserRouter } from "react-router-dom";
import { AppLayout } from "./App";
import { Home } from "./Home";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    children: [
      { index: true, element: <Home /> },
      { path: "*", element: <div className="card">Not found.</div> },
    ],
  },
]);
