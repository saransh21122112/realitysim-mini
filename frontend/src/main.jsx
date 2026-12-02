import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { AuthGate } from "./components/Auth.jsx";
import "@fontsource-variable/inter";
import "./styles.css";
import "./shell.css";

createRoot(document.getElementById("root")).render(<AuthGate><App /></AuthGate>);
