import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { setUpNavMore } from "./navMore";
import "./styles.css";

// print every source list in full, not just the open ones
window.addEventListener("beforeprint", () => {
  for (const d of document.querySelectorAll("details.sources")) (d as HTMLDetailsElement).open = true;
});

// The home page arrives with the app's first drawing already in the root (vite.config.ts, homePage), so a reader may
// have started typing a question before the app starts: the app takes over what they typed, and the cursor.
const early = document.querySelector<HTMLTextAreaElement>("#root textarea#q");
const typed = early?.value ?? "";
const typing = early !== null && document.activeElement === early;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App typed={typed} typing={typing} />
  </StrictMode>,
);
setUpNavMore();
