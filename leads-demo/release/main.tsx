import type { CSSProperties } from "react";
import { createRoot } from "react-dom/client";
import App from "./generated/demo_page";

const wrap: CSSProperties = { maxWidth: 440, margin: "0 auto", padding: "10px 14px", boxSizing: "border-box", font: "13px/1.5 system-ui, sans-serif", color: "#3D4650" };
const cell: CSSProperties = { borderTop: "1px solid #D5DAE0", padding: "6px 6px 6px 0", textAlign: "left", verticalAlign: "top" };

// Recorded results. Everything except the first-run figures was rerun on the code in this package.
const RESULTS: [string, string, string][] = [
  ["Demo fixtures (the 16 messages shown)", "0 mismatches", "Rules were tuned on these. A regression check, not accuracy."],
  ["Development challenge, 18 cases", "5/18 before fixes, 18/18 now", "Fixes were written against these cases."],
  ["Second frozen set, 16 cases", "6/16 first run, 11/16 now", "Same author as the rules. Later runs are development retests."],
  ["Separate-author set, 16 conversations", "0 of 11 appointments found", "The 5 non-appointments were correctly ignored (no false positives)."],
];

const banner = (
  <div style={{ ...wrap, paddingBottom: 0 }}>
    <div style={{ background: "#FFF4D6", border: "1px solid #E5C466", borderRadius: 10, padding: "8px 10px" }}>
      Invented data. A narrow social-invite demo that <b>found 0 of 11</b> appointments written by a separate author.{" "}
      <a href="#about">Results and limits</a>
    </div>
  </div>
);

const about = (
  <footer id="about" style={{ ...wrap, padding: "16px 14px 96px" }}>
    <h2 style={{ fontSize: 16, margin: "0 0 6px" }}>Try it</h2>
    <p style={{ margin: "0 0 10px" }}>
      Choose Yes or No on a card (or swipe it). Tap a card to read the message behind it. Restore a No from the Bin. The dentist
      card is a reschedule: say Yes, then open Calendar. The 📥 button lists every message, including ignored ones.
    </p>
    <h2 style={{ fontSize: 16, margin: "0 0 6px" }}>Recorded results</h2>
    <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 12 }}>
      <tbody>
        {RESULTS.map(([set, result, meaning]) => (
          <tr key={set}>
            <td style={cell}>{set}</td>
            <td style={{ ...cell, fontWeight: 700 }}>{result}</td>
            <td style={cell}>{meaning}</td>
          </tr>
        ))}
      </tbody>
    </table>
    <p>
      These counts come from small hand-written sets. None supports a claim about real-world accuracy. A broader experimental
      reader is separate research, does not generalise and is not included.
    </p>
    <h2 style={{ fontSize: 16, margin: "0 0 6px" }}>Scope and provenance</h2>
    <p>
      A replay of a Grokbot hackathon concept. The cards were computed ahead of time by local rules; this page reads no
      accounts, calls no model or server, sends nothing and keeps nothing after you close it. It covers social invitations plus a
      few haircut, dentist and teacher cases, in October 2026, Toronto time. Messages, people, places and businesses are made up
      (names not checked against any registry). Code and test material were developed with AI assistance. No sole-ownership
      claim is made; licence and publication rights are not yet decided. <a href="./NOTICES.txt">Third-party notices</a>.
    </p>
  </footer>
);

createRoot(document.getElementById("root")!).render(<>{banner}<App />{about}</>);
