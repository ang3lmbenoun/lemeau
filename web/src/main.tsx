import "@fontsource-variable/inter";
import "@fontsource-variable/newsreader";
import React from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { App } from "./App";
import { applyScale } from "./lib/scale";

applyScale();

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
