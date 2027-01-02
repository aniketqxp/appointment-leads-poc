import type { CSSProperties } from "react";
import { createRoot } from "react-dom/client";
import StructuredApp from "./StructuredApp";

const wrap: CSSProperties = {
  maxWidth: 440,
  margin: "0 auto",
  padding: "16px 14px 96px",
  boxSizing: "border-box",
  font: "13px/1.5 system-ui, sans-serif",
  color: "#3D4650",
};
const cell: CSSProperties = {
  borderTop: "1px solid #D5DAE0",
  padding: "6px 6px 6px 0",
  textAlign: "left",
  verticalAlign: "top",
};

// Preserved historical results from the repository (README.md, RELEASE.md, events_eval/).
// None of these figures are invented; this candidate adds no accuracy benchmark claim.
const HISTORICAL_RESULTS: [string, string, string][] = [
  ["Social-invite demo fixtures (16 messages)", "0 mismatches", "Tuned regression check for the approved social-invite demo."],
  ["Development challenge (18 cases)", "5/18 before fixes, 18/18 now", "Rules were written against these cases."],
  ["Second frozen set (16 cases)", "6/16 first run, 11/16 now", "Same author as the rules; reruns are development retests."],
  ["Separate-author appointment threads (16)", "0/11 in social-invite demo; 11/11 detected, 14/16 fully correct in events.py free-text", "Shows why social-invite rules do not cover general appointments."],
  ["12 new free-text probes (events_eval)", "0/12 fully correct (6 -> 1 confident wrong)", "Free-text rules did not generalise to unseen appointment wording."],
  ["This staged VEVENT replay (13 authored turns)", "Deterministic execution of structured_events()", "Authored synthetic walkthrough of protocol states, not an independent accuracy score."],
];

const about = (
  <footer id="about" style={wrap}>
    <h2 style={{ fontSize: 16, margin: "0 0 6px", color: "#1B1F24" }}>Why structured inputs instead of free text</h2>
    <p style={{ margin: "0 0 10px" }}>
      Free-text rules struggled to generalise to unseen appointment phrasing (0/12 fully correct on the 12 new probes).
      The experimental <code>structured_events</code> lane in <code>appointment_leads/events.py</code> takes a narrower,
      deterministic path: it reads only explicit RFC 5545/5546-style <code>VEVENT</code> fields (<code>UID</code>,{" "}
      <code>DTSTART</code> in UTC or a supported IANA <code>TZID</code>, <code>SEQUENCE</code>, <code>METHOD</code>,{" "}
      <code>STATUS</code>, <code>ORGANIZER</code>, <code>ATTENDEE PARTSTAT</code>) and ignores prose outside{" "}
      <code>VEVENT</code> blocks.
    </p>
    <p style={{ margin: "0 0 10px" }}>
      Step through the 13 turns with the controls below to see the exact state sequence returned by{" "}
      <code>appointment_leads/events.py</code>: inbound <code>REQUEST</code> stays <code>tentative</code> (even if it
      claims <code>STATUS:CONFIRMED</code>), a valid <code>REPLY</code> moves to <code>confirmed</code>, a higher{" "}
      <code>SEQUENCE</code> update resets to <code>tentative</code>, a stale lower <code>SEQUENCE</code> is ignored,{" "}
      <code>CANCEL</code> marks <code>cancelled</code>, and conflicting or untrusted controls move to{" "}
      <code>review_needed</code> with the time withheld.
    </p>

    <h2 style={{ fontSize: 16, margin: "0 0 6px", color: "#1B1F24" }}>Fixture trust vs real authentication</h2>
    <p style={{ margin: "0 0 10px" }}>
      In this replay, <code>mine=true</code> is a simple synthetic fixture flag standing in for an owner-originated{" "}
      <code>METHOD:REPLY</code>. It is <strong>not</strong> sender authentication: there is no DKIM, S/MIME, OAuth, or
      real mailbox/calendar verification. Turn <code>m13</code> shows the converse control: an inbound{" "}
      <code>METHOD:REPLY</code> with <code>mine=false</code> is rejected as untrusted and moved to{" "}
      <code>review_needed</code>.
    </p>

    <h2 style={{ fontSize: 16, margin: "0 0 6px", color: "#1B1F24" }}>Historical results (preserved)</h2>
    <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 12, marginBottom: 10 }}>
      <tbody>
        {HISTORICAL_RESULTS.map(([set, result, meaning]) => (
          <tr key={set}>
            <td style={cell}>{set}</td>
            <td style={{ ...cell, fontWeight: 700 }}>{result}</td>
            <td style={cell}>{meaning}</td>
          </tr>
        ))}
      </tbody>
    </table>

    <h2 style={{ fontSize: 16, margin: "0 0 6px", color: "#1B1F24" }}>Scope and provenance</h2>
    <p style={{ margin: 0 }}>
      Separate staged candidate alongside the approved social-invite demo; it does not replace{" "}
      <code>release-package/</code> or the live site. All people, clinics, addresses (<code>@example.com</code>), and{" "}
      <code>VEVENT</code> payloads are synthetic. State snapshots were computed ahead of time by{" "}
      <code>appointment_leads/events.py</code>; this page connects to no accounts, sends no replies, writes no calendar
      events, and makes no network requests. <a href="./NOTICES.txt">Third-party notices</a>.
    </p>
  </footer>
);

createRoot(document.getElementById("root")!).render(
  <>
    <StructuredApp />
    {about}
  </>
);
