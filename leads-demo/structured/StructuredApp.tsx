import { useState, useEffect, useMemo, type CSSProperties, type ReactNode, type MouseEvent } from "react";
import { REPLAY_DATA, type RecordedEvent, type RecordedTurn } from "./generated/replay_data";

// Reuses the existing app visual language (web/demo_page.tsx) for the staged structured VEVENT replay.
const C = {
  bg: "#F4F6F8",
  card: "#FFFFFF",
  white: "#FFFFFF",
  ink: "#1B1F24",
  soft: "#5F6B76",
  faint: "#9AA3AD",
  line: "#E3E7EB",
  green: "#0E9F4F",
  greenDark: "#0B7E3F",
  greenBg: "#EAF8F0",
  dotted: "#9AA0A6",
  noBg: "#FDECEC",
  no: "#D92D20",
  warnBg: "#FEF3C7",
  warn: "#92400E",
  slate: "#475569",
  sh1: "0 1px 4px rgba(20,30,40,0.12)",
  sh2: "0 6px 20px rgba(20,30,40,0.08)",
  sh3: "0 8px 24px rgba(20,30,40,0.25)",
  scrim: "rgba(20,30,40,0.35)",
};

const DAYS: [string, string][] = [
  ["2027-02-09", "Tue, Feb 9"],
  ["2027-02-10", "Wed, Feb 10"],
  ["2027-02-11", "Thu, Feb 11"],
  ["2027-02-12", "Fri, Feb 12"],
  ["2027-02-13", "Sat, Feb 13"],
];

const DAY_LABEL: Record<string, string> = Object.fromEntries(DAYS);

function fmtHour(h: number): string {
  const hh = Math.floor(h);
  const mm = Math.round((h - hh) * 60);
  const ap = hh >= 12 ? "PM" : "AM";
  const h12 = ((hh + 11) % 12) + 1;
  return `${h12}:${String(mm).padStart(2, "0")} ${ap}`;
}

function fmtSlot(ev: RecordedEvent): string | null {
  if (!ev.day || ev.hour === null) return null;
  const d = DAY_LABEL[ev.day] ?? ev.day;
  return `${d} at ${fmtHour(ev.hour)}`;
}

function EventGlyph({ kind, size = 32 }: { kind: "vevent" | "reply" | "prose"; size?: number }) {
  const bg = kind === "reply" ? C.green : kind === "prose" ? C.faint : C.slate;
  const path =
    kind === "reply"
      ? "M9 16.5l4.5 4.5L23 11.5"
      : kind === "prose"
        ? "M7 9h18v12H14l-5 4v-4H7z M11 13h10 M11 17h6"
        : "M8 10h16v14H8z M8 14h16 M12 7v4 M20 7v4";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      style={{ flex: "0 0 auto", display: "block" }}
      aria-label={kind === "reply" ? "Fixture owner reply" : kind === "prose" ? "Free-text message" : "VEVENT payload"}
      role="img"
    >
      <rect width={32} height={32} rx={9} fill={bg} />
      <path d={path} fill="none" stroke={C.white} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

function stateBadge(state: RecordedEvent["state"]): { label: string; bg: string; fg: string } {
  if (state === "confirmed") return { label: "confirmed", bg: C.greenBg, fg: C.greenDark };
  if (state === "tentative") return { label: "tentative", bg: C.bg, fg: C.slate };
  if (state === "review_needed") return { label: "review_needed", bg: C.warnBg, fg: C.warn };
  return { label: "cancelled", bg: C.noBg, fg: C.no };
}

function cardPrompt(ev: RecordedEvent, summary: string | null): string {
  const name = summary ? `${summary} (${ev.who})` : ev.who;
  const slot = fmtSlot(ev);
  if (ev.state === "confirmed") {
    return `${name} is confirmed for ${slot ?? "scheduled time"} via trusted fixture reply.`;
  }
  if (ev.state === "tentative") {
    if (ev.action === "reschedule") {
      return `${name} moved to ${slot ?? "a new time"}. Still tentative until you accept this revision.`;
    }
    return `${name} proposed ${slot ?? "a time"}. Waiting on an owner reply to confirm.`;
  }
  if (ev.state === "review_needed") {
    return `${name} needs manual review. Time is withheld (${ev.reason}).`;
  }
  return `${name} was cancelled${slot ? ` (was ${slot})` : ""}.`;
}

export default function StructuredApp() {
  const total = REPLAY_DATA.turns.length;
  const [view, setView] = useState<"cards" | "calendar">("cards");
  const [stepIdx, setStepIdx] = useState<number>(total); // 1..total
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [openUid, setOpenUid] = useState<string>("");
  const [showLog, setShowLog] = useState<boolean>(false);
  const [showRawId, setShowRawId] = useState<string>("");

  useEffect(() => {
    if (!playing) return undefined;
    if (stepIdx >= total) {
      setPlaying(false);
      return undefined;
    }
    const t = setTimeout(() => setStepIdx((s) => Math.min(total, s + 1)), 2200 / speed);
    return () => clearTimeout(t);
  }, [playing, stepIdx, speed, total]);

  const currentStep = REPLAY_DATA.steps[stepIdx - 1];
  const latestTurn = REPLAY_DATA.turns[stepIdx - 1];
  const arrivedTurns = useMemo(() => REPLAY_DATA.turns.slice(0, stepIdx), [stepIdx]);
  const turnById = useMemo(() => {
    const map: Record<string, RecordedTurn> = {};
    for (const t of REPLAY_DATA.turns) map[t.msg_id] = t;
    return map;
  }, []);

  const summaryByUid = useMemo(() => {
    const map: Record<string, string> = {};
    for (const t of arrivedTurns) {
      if (t.uid && t.summary) map[t.uid] = t.summary;
    }
    return map;
  }, [arrivedTurns]);

  const events = currentStep.events;
  const counts = useMemo(() => {
    const c = { tentative: 0, confirmed: 0, review_needed: 0, cancelled: 0 };
    for (const ev of events) c[ev.state] += 1;
    return c;
  }, [events]);

  const startReplay = () => {
    setOpenUid("");
    setStepIdx(1);
    setPlaying(true);
  };

  const reset = () => {
    setPlaying(false);
    setStepIdx(total);
    setOpenUid("");
  };

  const pill = (on: boolean): CSSProperties => ({
    flex: 1,
    padding: "9px 0",
    borderRadius: 999,
    border: "none",
    cursor: "pointer",
    fontSize: 15,
    fontWeight: 600,
    background: on ? C.card : "transparent",
    color: on ? C.ink : C.soft,
    boxShadow: on ? C.sh1 : "none",
  });
  const tiny: CSSProperties = { fontSize: 12, color: C.soft };

  const sheet = (title: string, onClose: () => void, body: ReactNode) => (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: C.scrim,
        zIndex: 20,
        display: "flex",
        alignItems: "flex-end",
        justifyContent: "center",
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "100%",
          maxWidth: 440,
          maxHeight: "78vh",
          overflowY: "auto",
          background: C.card,
          borderRadius: "22px 22px 0 0",
          padding: 16,
          boxSizing: "border-box",
        }}
        onClick={(e: MouseEvent<HTMLDivElement>) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <span style={{ fontWeight: 700, fontSize: 17, color: C.ink }}>{title}</span>
          <button
            style={{
              border: "none",
              background: C.bg,
              color: C.ink,
              borderRadius: 999,
              padding: "6px 12px",
              fontWeight: 600,
              cursor: "pointer",
            }}
            onClick={onClose}
          >
            Close
          </button>
        </div>
        {body}
      </div>
    </div>
  );

  const renderCard = (ev: RecordedEvent) => {
    const badge = stateBadge(ev.state);
    const expanded = openUid === ev.uid;
    const fresh = currentStep.affected_uid === ev.uid && currentStep.effect !== "no_change";
    const summary = summaryByUid[ev.uid] ?? null;
    const evTurns = ev.evidence.map((id) => turnById[id]).filter(Boolean);
    const toggle = () => setOpenUid(expanded ? "" : ev.uid);

    return (
      <div
        key={ev.uid}
        style={{
          background: C.card,
          borderRadius: 20,
          padding: 16,
          marginBottom: 12,
          boxShadow: C.sh2,
          border: fresh ? `2px solid ${C.green}` : `1px solid ${C.line}`,
          opacity: ev.state === "cancelled" ? 0.82 : 1,
        }}
      >
        <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
          <EventGlyph kind={ev.acknowledged ? "reply" : "vevent"} size={34} />
          <div
            role="button"
            tabIndex={0}
            aria-expanded={expanded}
            onClick={toggle}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                toggle();
              }
            }}
            style={{ flex: 1, minWidth: 0, cursor: "pointer" }}
          >
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", marginBottom: 6 }}>
              <span
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  padding: "2px 8px",
                  borderRadius: 999,
                  background: badge.bg,
                  color: badge.fg,
                }}
              >
                {badge.label}
              </span>
              <span style={{ fontSize: 11, color: C.soft, fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace" }}>
                {ev.uid}
              </span>
              {ev.sequence !== null ? (
                <span style={{ fontSize: 11, color: C.faint }}>SEQ {ev.sequence}</span>
              ) : null}
            </div>
            <div style={{ fontSize: 16, lineHeight: "22px", color: C.ink, fontWeight: 500 }}>
              {cardPrompt(ev, summary)}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 8, fontSize: 12, color: C.soft }}>
              <span>action: {ev.action}</span>
              <span>acknowledged: {String(ev.acknowledged)}</span>
              <span>evidence: {ev.evidence.join(", ")}</span>
            </div>
            <div style={{ fontSize: 12, color: C.soft, marginTop: 4 }}>
              reason: <span style={{ color: C.ink }}>{ev.reason}</span>
            </div>
          </div>
        </div>

        {expanded ? (
          <div style={{ marginTop: 12, borderTop: `1px solid ${C.line}`, paddingTop: 10 }}>
            <div style={{ ...tiny, marginBottom: 6, fontWeight: 600 }}>
              Evidence turns ({evTurns.length}) — tap a turn to toggle raw VEVENT
            </div>
            {evTurns.map((t) => {
              const rawOpen = showRawId === `${ev.uid}:${t.msg_id}`;
              return (
                <div
                  key={t.msg_id}
                  style={{
                    background: C.bg,
                    borderRadius: 12,
                    padding: "8px 10px",
                    marginBottom: 6,
                    fontSize: 13,
                    color: C.ink,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 6, flexWrap: "wrap" }}>
                    <span style={{ fontWeight: 600 }}>
                      {t.msg_id} · {t.label}
                    </span>
                    <span style={tiny}>{t.mine ? "mine=true (fixture)" : "mine=false"}</span>
                  </div>
                  <div style={{ ...tiny, marginTop: 2 }}>{t.note}</div>
                  <button
                    type="button"
                    onClick={() => setShowRawId(rawOpen ? "" : `${ev.uid}:${t.msg_id}`)}
                    style={{
                      marginTop: 6,
                      border: `1px solid ${C.line}`,
                      background: C.card,
                      color: C.ink,
                      borderRadius: 8,
                      padding: "3px 8px",
                      fontSize: 11,
                      cursor: "pointer",
                    }}
                  >
                    {rawOpen ? "Hide raw payload" : "Show raw VEVENT"}
                  </button>
                  {rawOpen ? (
                    <pre
                      style={{
                        margin: "6px 0 0",
                        padding: 8,
                        background: C.card,
                        borderRadius: 8,
                        border: `1px solid ${C.line}`,
                        fontSize: 11,
                        lineHeight: 1.4,
                        overflowX: "auto",
                        whiteSpace: "pre-wrap",
                        wordBreak: "break-word",
                      }}
                    >
                      {t.text.trim()}
                    </pre>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : (
          <div style={{ fontSize: 11, color: C.faint, marginTop: 8 }}>
            Tap card (or press Enter) to inspect evidence turns and raw VEVENT
          </div>
        )}
      </div>
    );
  };

  const renderCalendar = () => {
    const scheduled = events.filter((e) => e.state !== "cancelled" && e.day !== null && e.hour !== null);
    const withheld = events.filter((e) => e.state === "review_needed");
    const cancelled = events.filter((e) => e.state === "cancelled");

    return (
      <div>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginBottom: 14, ...tiny }}>
          <span>
            <span
              style={{
                display: "inline-block",
                width: 14,
                height: 14,
                borderRadius: 4,
                background: C.green,
                verticalAlign: "middle",
                marginRight: 4,
              }}
            />
            Confirmed
          </span>
          <span>
            <span
              style={{
                display: "inline-block",
                width: 10,
                height: 10,
                borderRadius: 4,
                border: `2px dotted ${C.dotted}`,
                verticalAlign: "middle",
                marginRight: 4,
              }}
            />
            Tentative (needs reply)
          </span>
        </div>

        {DAYS.map(([day, label]) => {
          const items = scheduled
            .filter((e) => e.day === day)
            .sort((a, b) => (a.hour ?? 0) - (b.hour ?? 0));
          return (
            <div key={day} style={{ marginBottom: 14 }}>
              <div style={{ fontWeight: 700, fontSize: 14, color: C.ink, marginBottom: 6 }}>{label}</div>
              {items.length ? (
                items.map((ev) => {
                  const ok = ev.state === "confirmed";
                  const summary = summaryByUid[ev.uid] ?? ev.who;
                  return (
                    <div
                      key={ev.uid}
                      style={{
                        borderRadius: 14,
                        padding: "10px 12px",
                        marginBottom: 8,
                        background: ok ? C.green : C.card,
                        border: ok ? `2px solid ${C.green}` : `2px dotted ${C.dotted}`,
                        color: ok ? C.white : C.ink,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                        <span style={{ fontWeight: 700, fontSize: 15 }}>{summary}</span>
                        <span style={{ fontSize: 13, fontWeight: 600 }}>
                          {ev.hour !== null ? fmtHour(ev.hour) : ""}
                        </span>
                      </div>
                      <div style={{ fontSize: 12, opacity: 0.88 }}>
                        {ev.who} · {ev.state} · SEQ {ev.sequence ?? 0}
                      </div>
                    </div>
                  );
                })
              ) : (
                <div style={{ ...tiny, color: C.faint }}>Free</div>
              )}
            </div>
          );
        })}

        {withheld.length ? (
          <div style={{ marginBottom: 14 }}>
            <div style={{ fontWeight: 700, fontSize: 14, color: C.warn, marginBottom: 6 }}>
              Time withheld — review_needed ({withheld.length})
            </div>
            {withheld.map((ev) => (
              <div
                key={ev.uid}
                style={{
                  borderRadius: 14,
                  padding: "10px 12px",
                  marginBottom: 8,
                  background: C.warnBg,
                  border: `1px solid ${C.warn}`,
                  color: C.ink,
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 14 }}>{summaryByUid[ev.uid] ?? ev.who}</div>
                <div style={{ fontSize: 12, color: C.warn }}>{ev.reason}</div>
              </div>
            ))}
          </div>
        ) : null}

        {cancelled.length ? (
          <div style={{ marginBottom: 14 }}>
            <div style={{ fontWeight: 700, fontSize: 14, color: C.soft, marginBottom: 6 }}>
              Cancelled ({cancelled.length})
            </div>
            {cancelled.map((ev) => (
              <div
                key={ev.uid}
                style={{
                  borderRadius: 14,
                  padding: "10px 12px",
                  marginBottom: 8,
                  background: C.card,
                  border: `1px solid ${C.line}`,
                  color: C.soft,
                }}
              >
                <div style={{ fontWeight: 600, fontSize: 14, textDecoration: "line-through" }}>
                  {summaryByUid[ev.uid] ?? ev.who}
                </div>
                <div style={{ fontSize: 12 }}>{ev.reason}</div>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    );
  };

  return (
    <div style={{ background: C.bg, display: "flex", justifyContent: "center", colorScheme: "light" }}>
      <div style={{ width: "100%", maxWidth: 440, padding: "16px 14px 20px", boxSizing: "border-box" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <div>
            <div style={{ fontSize: 22, fontWeight: 800, color: C.ink }}>Structured invites</div>
            <div style={tiny}>Synthetic VEVENT replay · real events.py output</div>
          </div>
          <button
            type="button"
            title="Inspect all incoming turns"
            onClick={() => setShowLog(true)}
            style={{
              border: "none",
              background: C.card,
              borderRadius: 999,
              padding: "6px 10px",
              cursor: "pointer",
              color: C.soft,
              fontSize: 13,
              boxShadow: C.sh1,
            }}
          >
            {`📥 ${stepIdx}/${total}`}
          </button>
        </div>

        {/* Step-by-step trace strip for the latest arrived turn */}
        <div
          style={{
            background: C.card,
            border: `1px solid ${C.line}`,
            borderRadius: 14,
            padding: "10px 12px",
            marginBottom: 12,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: C.ink }}>
              Step {stepIdx}/{total} · {latestTurn.msg_id}: {latestTurn.label}
            </span>
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                color: currentStep.effect === "no_change" ? C.soft : C.greenDark,
              }}
            >
              {currentStep.effect === "no_change"
                ? "no state change"
                : currentStep.effect === "created"
                  ? "event created"
                  : "state updated"}
            </span>
          </div>
          <div style={{ fontSize: 12, color: C.soft, marginTop: 4 }}>{latestTurn.note}</div>
        </div>

        <div style={{ display: "flex", background: C.line, borderRadius: 999, padding: 4, marginBottom: 14 }}>
          <button type="button" style={pill(view === "cards")} onClick={() => setView("cards")}>
            {`State cards (${events.length})`}
          </button>
          <button type="button" style={pill(view === "calendar")} onClick={() => setView("calendar")}>
            Calendar
          </button>
        </div>

        {view === "cards" ? (
          <div>
            {events.length === 0 ? (
              <div
                style={{
                  textAlign: "center",
                  padding: "32px 14px",
                  background: C.card,
                  borderRadius: 20,
                  border: `1px solid ${C.line}`,
                  color: C.soft,
                  fontSize: 14,
                }}
              >
                No events returned yet. Step 1 was ambiguous free text outside a VEVENT block, so{" "}
                <code>structured_events</code> produced 0 events.
              </div>
            ) : (
              events.map((ev) => renderCard(ev))
            )}
            <div style={{ display: "flex", justifyContent: "center", flexWrap: "wrap", gap: 10, marginTop: 8, ...tiny }}>
              <span>confirmed: {counts.confirmed}</span>
              <span>tentative: {counts.tentative}</span>
              <span>review_needed: {counts.review_needed}</span>
              <span>cancelled: {counts.cancelled}</span>
            </div>
          </div>
        ) : (
          renderCalendar()
        )}
      </div>

      {/* Bottom playback & step control pill, matching web/demo_page.tsx */}
      <div
        style={{
          position: "fixed",
          bottom: 16,
          left: "50%",
          transform: "translateX(-50%)",
          display: "flex",
          gap: 4,
          alignItems: "center",
          background: C.ink,
          borderRadius: 999,
          padding: 4,
          boxShadow: C.sh3,
          zIndex: 10,
        }}
      >
        <button
          type="button"
          title="Previous step"
          disabled={stepIdx <= 1}
          onClick={() => {
            setPlaying(false);
            setStepIdx((s) => Math.max(1, s - 1));
          }}
          style={{
            border: "none",
            background: "transparent",
            color: stepIdx <= 1 ? C.soft : C.white,
            padding: "7px 8px",
            cursor: stepIdx <= 1 ? "default" : "pointer",
            fontSize: 13,
          }}
        >
          ◀
        </button>
        <button
          type="button"
          title={playing ? "Pause" : "Play replay"}
          onClick={() => (playing ? setPlaying(false) : stepIdx >= total ? startReplay() : setPlaying(true))}
          style={{
            border: "none",
            background: C.green,
            color: C.white,
            borderRadius: 999,
            padding: "7px 14px",
            fontWeight: 700,
            cursor: "pointer",
            fontSize: 13,
          }}
        >
          {playing ? "⏸ Pause" : stepIdx >= total ? "▶ Play replay" : "▶ Resume"}
        </button>
        <button
          type="button"
          title="Next step"
          disabled={stepIdx >= total}
          onClick={() => {
            setPlaying(false);
            setStepIdx((s) => Math.min(total, s + 1));
          }}
          style={{
            border: "none",
            background: "transparent",
            color: stepIdx >= total ? C.soft : C.white,
            padding: "7px 8px",
            cursor: stepIdx >= total ? "default" : "pointer",
            fontSize: 13,
          }}
        >
          ▶
        </button>
        <button
          type="button"
          title="Playback speed"
          onClick={() => setSpeed(speed === 1 ? 2 : speed === 2 ? 4 : 1)}
          style={{ border: "none", background: "transparent", color: C.white, padding: "7px 8px", cursor: "pointer", fontSize: 13 }}
        >
          {`${speed}x`}
        </button>
        <button
          type="button"
          title="Reset to final state"
          onClick={reset}
          style={{ border: "none", background: "transparent", color: C.white, padding: "7px 10px", cursor: "pointer", fontSize: 13 }}
        >
          ↺
        </button>
      </div>

      {showLog
        ? sheet(`Incoming turns (${stepIdx}/${total})`, () => setShowLog(false), (
            <div>
              {arrivedTurns
                .slice()
                .reverse()
                .map((t) => {
                  const st = REPLAY_DATA.steps[t.step - 1];
                  const kind = !t.method ? "prose" : t.mine ? "reply" : "vevent";
                  return (
                    <div
                      key={t.msg_id}
                      style={{
                        display: "flex",
                        gap: 10,
                        padding: "8px 0",
                        borderBottom: `1px solid ${C.line}`,
                        opacity: st.effect === "no_change" ? 0.65 : 1,
                      }}
                    >
                      <EventGlyph kind={kind} size={26} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 6, flexWrap: "wrap" }}>
                          <span style={{ fontWeight: 600, fontSize: 13, color: C.ink }}>
                            {t.msg_id} · {t.who}
                          </span>
                          <span style={tiny}>{t.at}</span>
                        </div>
                        <div style={{ fontSize: 12, fontWeight: 600, color: C.ink }}>{t.label}</div>
                        <div style={{ fontSize: 12, color: C.soft }}>{t.note}</div>
                        <div style={{ fontSize: 11, color: st.effect === "no_change" ? C.faint : C.greenDark, marginTop: 2 }}>
                          {st.effect === "no_change"
                            ? "ignored / no state change"
                            : `${st.effect} (${st.affected_uid})`}
                        </div>
                      </div>
                    </div>
                  );
                })}
            </div>
          ))
        : null}
    </div>
  );
}
