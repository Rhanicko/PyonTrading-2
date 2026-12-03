import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./styles/market-desk.css";
import "./styles/workspaces.css";

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

