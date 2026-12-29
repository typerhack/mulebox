import "./styles/index.css";
import "./lib/away";  // first: it takes its key out of the address before the route is read

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { Guard } from "./features/screens/InPlace";
import { startLook } from "./lib/prefs";

startLook();
const root = document.getElementById("root");
if (root) createRoot(root).render(<StrictMode><Guard whole><App /></Guard></StrictMode>);
