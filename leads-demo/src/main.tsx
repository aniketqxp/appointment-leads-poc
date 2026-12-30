import { createRoot } from "react-dom/client";
import App from "../../web/demo_page";

// Provenance note for this private wrapper only; the shared page in web/ is unchanged.
const note = (
  <footer style={{ maxWidth: 440, margin: "0 auto", padding: "12px 14px 24px", font: "12px/1.5 system-ui, sans-serif", color: "#555" }}>
    Private synthetic demo of a narrow social-invite detector (plus a few haircut, dentist and teacher cases), not a general
    appointment reader. Its fixtures were used to tune it, so they are not independent tests. On a separately authored
    appointment set it found 0 of 11. A broader experimental layer is separate research, does not generalise, and is not used here.
  </footer>
);

createRoot(document.getElementById("root")!).render(<><App />{note}</>);
