import { useState, useEffect, useMemo, useRef, type CSSProperties, type ReactNode, type MouseEvent, type PointerEvent } from "grok/canvas";

// Synthetic demo data only: every person, message and event is made up.
type Msg = { src: string; who: string; txt: string; at: string; lead: string | null; kind: string };
type Lead = { id: string; who: string; src: string; emo: string; title: string; q: string; date: string | null; s: number; e: number; place: string | null; move: string | null };
type Ev = { title: string; emo: string; date: string; s: number; e: number; place: string | null };

const CAL: Ev[] = [
  { title: "Spin class", emo: "🚴", date: "2026-10-26", s: 19, e: 20, place: "RideCycle, Liberty Village" },
  { title: "Book club at Maya's", emo: "📚", date: "2026-10-27", s: 18.5, e: 20, place: "the Annex" },
  { title: "Dental cleaning", emo: "🦷", date: "2026-10-28", s: 9.5, e: 10.5, place: "Maple Grove Dental, King St" },
  { title: "Soccer league game", emo: "⚽", date: "2026-10-29", s: 17, e: 18, place: "Cherry Beach" },
  { title: "Halloween party at Theo's", emo: "🎃", date: "2026-10-30", s: 19.5, e: 23, place: "Roncesvalles" },
  { title: "Biscuit's vet checkup", emo: "🐶", date: "2026-10-31", s: 10, e: 11, place: "Paws & Whiskers, Danforth" },
  { title: "Lunch with Priya", emo: "🥗", date: "2026-10-31", s: 12.5, e: 14, place: "Cafe Lumen, King West" },
  { title: "Brunch with Mom & Dad", emo: "🥞", date: "2026-11-01", s: 11, e: 13, place: "Mississauga" },
];

const LEADS: Lead[] = [
  { id: "L01", who: "Harriet Quill", src: "gmail", emo: "🍜", title: "Dinner with Harriet", q: "Harriet wants to take you to dinner Wed at 7:30 PM at Khao Thai to celebrate her new job. Go?", date: "2026-10-28", s: 19.5, e: 21, place: "Khao Thai, Ossington", move: null },
  { id: "L08", who: "Luna Marchetti", src: "instagram", emo: "🧗", title: "Climbing with Luna", q: "Luna wants to go climbing Sun at 3:00 PM at Boulderhaus. Go?", date: "2026-11-01", s: 15, e: 17, place: "Boulderhaus, the Junction", move: null },
  { id: "L13", who: "Dmitri Vasko", src: "instagram", emo: "🎲", title: "Game night at Dmitri's", q: "Dmitri's game night is Thu at 6:30 PM, but you'd be rushing over from soccer. Still go?", date: "2026-10-29", s: 18.5, e: 22, place: "the Junction", move: null },
  { id: "L20", who: "Benedikt Sorell", src: "outlook", emo: "👋", title: "Catch-up with Ben", q: "Ben wants to catch up sometime next week, no day picked yet. Go?", date: null, s: 0, e: 0, place: null, move: null },
  { id: "L04", who: "Maple Grove Dental", src: "gmail", emo: "🦷", title: "Dental cleaning", q: "The dentist needs to move your cleaning from Wed morning to Tue at 4:00 PM. Okay?", date: "2026-10-27", s: 16, e: 17, place: "Maple Grove Dental, King St", move: "Dental cleaning" },
  { id: "L14", who: "Talia Brennan", src: "gmail", emo: "🏫", title: "Parent-teacher chat", q: "Leo's teacher wants a parent-teacher chat Thu at 3:30 PM. Okay?", date: "2026-10-29", s: 15.5, e: 16, place: "Northside Elementary", move: null },
  { id: "L22", who: "Juno Park", src: "discord", emo: "🍻", title: "Pub trivia with Juno", q: "Juno wants you for pub trivia Sat at 8:00 PM. You already have the vet and lunch that day. Still go?", date: "2026-10-31", s: 20, e: 22, place: null, move: null },
  { id: "L12", who: "Felix Dunmore", src: "whatsapp", emo: "💈", title: "Haircut with Felix", q: "Felix can fit in your haircut Fri at 5:00 PM, before Theo's party. Book it?", date: "2026-10-30", s: 17, e: 17.75, place: "Fade Factory, Dundas West", move: null },
  { id: "L07", who: "Nadia Ferreira", src: "whatsapp", emo: "🍸", title: "Drinks with Nadia", q: "Nadia wants drinks tonight at 8:30 PM on the Danforth, right after spin. Go?", date: "2026-10-26", s: 20.5, e: 22, place: "the Danforth", move: null },
];

const MSGS: Msg[] = [
  { src: "gmail", who: "Harriet Quill", txt: "I got the job!! Let me take you out to celebrate. Wednesday at 7:30 at Khao Thai?", at: "Sat 9:12 AM", lead: "L01", kind: "ask" },
  { src: "instagram", who: "Boulderhaus", txt: "Members get 20% off chalk this weekend.", at: "Sat 10:00 AM", lead: null, kind: "noise" },
  { src: "instagram", who: "Luna Marchetti", txt: "climb at boulderhaus sunday around 3?? 🧗‍♀️", at: "Sat 2:30 PM", lead: "L08", kind: "ask" },
  { src: "whatsapp", who: "Mom", txt: "Don't forget brunch Sunday! Dad's making waffles ❤️", at: "Sat 6:05 PM", lead: null, kind: "noise" },
  { src: "instagram", who: "Dmitri Vasko", txt: "game night at mine thursday 6:30! bring snacks", at: "Sun 10:20 AM", lead: "L13", kind: "ask" },
  { src: "gmail", who: "RideCycle", txt: "Your receipt for Monday's 7 PM class.", at: "Sun 11:00 AM", lead: null, kind: "noise" },
  { src: "outlook", who: "Benedikt Sorell", txt: "Long time! Coffee or a walk sometime next week?", at: "Sun 3:15 PM", lead: "L20", kind: "ask" },
  { src: "messenger", who: "Theo Marsh", txt: "costume ideas thread lol 👻", at: "Sun 8:40 PM", lead: null, kind: "noise" },
  { src: "gmail", who: "Maple Grove Dental", txt: "Hi Aniket, Dr. Lam is out Wednesday morning. Could we move your cleaning to Tuesday, October 27 at 4:00 PM? Reply to confirm.", at: "Mon 8:05 AM", lead: "L04", kind: "ask" },
  { src: "gmail", who: "Talia Brennan", txt: "Hello! Would Thursday, October 29 at 3:30 PM work for Leo's parent-teacher interview?", at: "Mon 9:30 AM", lead: "L14", kind: "ask" },
  { src: "discord", who: "#announcements", txt: "Patch notes for the weekend update are up.", at: "Mon 11:00 AM", lead: null, kind: "noise" },
  { src: "discord", who: "Juno Park", txt: "trivia night at the pub sat at 8pm? our team needs a 4th", at: "Mon 12:15 PM", lead: "L22", kind: "ask" },
  { src: "whatsapp", who: "Felix Dunmore", txt: "Got a 5pm opening Friday if you want it ✂️", at: "Mon 1:00 PM", lead: "L12", kind: "ask" },
  { src: "instagram", who: "Luna Marchetti", txt: "ugh so sorry, tweaked my wrist. raincheck on climbing?", at: "Mon 2:45 PM", lead: "L08", kind: "cancel" },
  { src: "whatsapp", who: "Nadia Ferreira", txt: "drinks tonight on the danforth? 8:30ish 🍸", at: "Mon 4:10 PM", lead: "L07", kind: "ask" },
  { src: "gmail", who: "Parcel Express", txt: "Your package has shipped.", at: "Mon 5:00 PM", lead: null, kind: "noise" },
];

const DAYS: [string, string][] = [["2026-10-26", "Mon, Oct 26"], ["2026-10-27", "Tue, Oct 27"], ["2026-10-28", "Wed, Oct 28"], ["2026-10-29", "Thu, Oct 29"], ["2026-10-30", "Fri, Oct 30"], ["2026-10-31", "Sat, Oct 31"], ["2026-11-01", "Sun, Nov 1"]];
const BRAND: Record<string, [string, string]> = { gmail: ["#EA4335", "Gmail"], outlook: ["#0F6CBD", "Outlook"], instagram: ["#E1306C", "Instagram"], messenger: ["#0084FF", "Messenger"], whatsapp: ["#25D366", "WhatsApp"], discord: ["#5865F2", "Discord"], imessage: ["#34C759", "iMessage"] };
const C = { bg: "#F4F6F8", card: "#FFFFFF", white: "#FFFFFF", ink: "#1B1F24", soft: "#5F6B76", faint: "#9AA3AD", line: "#E3E7EB", green: "#0E9F4F", greenDark: "#0B7E3F", dotted: "#9AA0A6", noBg: "#FDECEC", no: "#D92D20", gray: "#888888", sh1: "0 1px 4px rgba(20,30,40,0.12)", sh2: "0 6px 20px rgba(20,30,40,0.08)", sh3: "0 8px 24px rgba(20,30,40,0.25)", scrim: "rgba(20,30,40,0.35)" };

function fmt(h: number): string {
  const hh = Math.floor(h);
  const mm = Math.round((h - hh) * 60);
  const ap = hh >= 12 ? "PM" : "AM";
  const h12 = ((hh + 11) % 12) + 1;
  return `${h12}:${String(mm).padStart(2, "0")} ${ap}`;
}

function Logo({ src, size }: { src: string; size?: number }) {
  const s = size ?? 30;
  const c = (BRAND[src] ?? [C.gray, ""])[0];
  const w = C.white;
  let g: ReactNode = null;
  if (src === "gmail") g = <path d="M7 10h18v13H7z M7 10l9 7 9-7" fill="none" stroke={w} strokeWidth={2.2} strokeLinejoin="round" />;
  else if (src === "outlook") g = <g><rect x={6} y={9} width={12} height={14} rx={2} fill={w} /><circle cx={12} cy={16} r={3.2} fill="none" stroke={c} strokeWidth={1.8} /><path d="M18 12h8v9h-8" fill="none" stroke={w} strokeWidth={1.8} /></g>;
  else if (src === "instagram") g = <g fill="none" stroke={w} strokeWidth={2.2}><rect x={8} y={8} width={16} height={16} rx={5} /><circle cx={16} cy={16} r={3.8} /><circle cx={21} cy={11} r={0.6} fill={w} /></g>;
  else if (src === "messenger") g = <g><path d="M16 7c-5 0-9 3.6-9 8.3 0 2.6 1.3 4.9 3.3 6.4V25l3-1.7c.9.3 1.8.4 2.7.4 5 0 9-3.6 9-8.4S21 7 16 7z" fill={w} /><path d="M11 18l3.5-3.6 2.3 2 3.2-2.2-3.5 3.7-2.3-2z" fill={c} /></g>;
  else if (src === "whatsapp") g = <g><path d="M16 7a9 9 0 0 0-7.8 13.4L7 25l4.7-1.2A9 9 0 1 0 16 7z" fill="none" stroke={w} strokeWidth={2.2} strokeLinejoin="round" /><path d="M12.5 13c.3 2.6 3 5.6 6 6.3l1.2-1.4-1.8-1-1 .8c-1-.4-2-1.4-2.4-2.4l.8-1-1-1.8z" fill={w} /></g>;
  else if (src === "discord") g = <g><path d="M9 11c2-1.4 4-2 4-2l.6 1.2h4.8L19 9s2 .6 4 2c1.4 3 2 6 1.8 9.5-1.6 1.2-3.2 1.9-4.6 2.3l-1-1.6c-2.4.7-4 .7-6.4 0l-1 1.6c-1.4-.4-3-1.1-4.6-2.3C7 17 7.6 14 9 11z" fill={w} /><circle cx={13} cy={16.5} r={1.6} fill={c} /><circle cx={19} cy={16.5} r={1.6} fill={c} /></g>;
  else g = <path d="M16 8c-5 0-9 3.2-9 7.2 0 2.3 1.3 4.3 3.4 5.6L9.6 24l3.8-2c.8.2 1.7.3 2.6.3 5 0 9-3.2 9-7.2S21 8 16 8z" fill={w} />;
  return (
    <svg width={s} height={s} viewBox="0 0 32 32" style={{ flex: "0 0 auto", display: "block" }}>
      <rect width={32} height={32} rx={9} fill={c} />
      {g}
    </svg>
  );
}

export default function App() {
  const total = MSGS.length;
  const [view, setView] = useState<string>("decisions");
  const [arrived, setArrived] = useState<number>(total);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [ans, setAns] = useState<Record<string, string>>({});
  const [open, setOpen] = useState<string>("");
  const [showLog, setShowLog] = useState<boolean>(false);
  const [showBin, setShowBin] = useState<boolean>(false);
  const [drag, setDrag] = useState<{ id: string; dx: number }>({ id: "", dx: 0 });
  const startX = useRef<number | null>(null);

  useEffect(() => {
    if (!playing) return undefined;
    if (arrived >= total) {
      setPlaying(false);
      return undefined;
    }
    const t = setTimeout(() => setArrived((a: number) => a + 1), 2400 / speed);
    return () => clearTimeout(t);
  }, [playing, arrived, speed, total]);

  const firstIdx = useMemo(() => {
    const m: Record<string, number> = {};
    MSGS.forEach((x: Msg, i: number) => {
      if (x.lead && m[x.lead] === undefined) m[x.lead] = i;
    });
    return m;
  }, []);
  const cancelIdx = useMemo(() => {
    const m: Record<string, number> = {};
    MSGS.forEach((x: Msg, i: number) => {
      if (x.lead && x.kind === "cancel") m[x.lead] = i;
    });
    return m;
  }, []);
  const visible = LEADS.filter((l: Lead) => firstIdx[l.id] !== undefined && firstIdx[l.id] < arrived);
  const off = (l: Lead): boolean => cancelIdx[l.id] !== undefined && cancelIdx[l.id] < arrived;
  const pending = visible.filter((l: Lead) => !ans[l.id] && !off(l)).sort((a: Lead, b: Lead) => firstIdx[b.id] - firstIdx[a.id]);
  const yesN = visible.filter((l: Lead) => ans[l.id] === "yes" && !off(l)).length;
  const bin = visible.filter((l: Lead) => ans[l.id] === "no");

  const answer = (id: string, a: string) => {
    setAns({ ...ans, [id]: a });
    setDrag({ id: "", dx: 0 });
    if (open === id) setOpen("");
  };
  const restore = (id: string) => {
    const n = { ...ans };
    delete n[id];
    setAns(n);
  };
  const start = () => {
    setAns({});
    setOpen("");
    setArrived(0);
    setPlaying(true);
  };
  const reset = () => {
    setPlaying(false);
    setArrived(total);
    setAns({});
    setOpen("");
  };

  const pill = (on: boolean): CSSProperties => ({ flex: 1, padding: "9px 0", borderRadius: 999, border: "none", cursor: "pointer", fontSize: 15, fontWeight: 600, background: on ? C.card : "transparent", color: on ? C.ink : C.soft, boxShadow: on ? C.sh1 : "none" });
  const bigBtn = (yes: boolean): CSSProperties => ({ flex: 1, padding: "12px 0", borderRadius: 14, border: "none", cursor: "pointer", fontSize: 16, fontWeight: 700, background: yes ? C.green : C.no, color: C.white });
  const tiny: CSSProperties = { fontSize: 12, color: C.soft };
  const stop = (e: PointerEvent<HTMLButtonElement>) => e.stopPropagation();
  const sheet = (title: string, onClose: () => void, body: ReactNode) => (
    <div style={{ position: "fixed", inset: 0, background: C.scrim, zIndex: 20, display: "flex", alignItems: "flex-end", justifyContent: "center" }} onClick={onClose}>
      <div style={{ width: "100%", maxWidth: 440, maxHeight: "78vh", overflowY: "auto", background: C.card, borderRadius: "22px 22px 0 0", padding: 16, boxSizing: "border-box" }} onClick={(e: MouseEvent<HTMLDivElement>) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <span style={{ fontWeight: 700, fontSize: 17, color: C.ink }}>{title}</span>
          <button style={{ border: "none", background: C.bg, color: C.ink, borderRadius: 999, padding: "6px 12px", fontWeight: 600, cursor: "pointer" }} onClick={onClose}>Close</button>
        </div>
        {body}
      </div>
    </div>
  );

  const card = (l: Lead) => {
    const dx = drag.id === l.id ? drag.dx : 0;
    const msgs = MSGS.slice(0, arrived).filter((m: Msg) => m.lead === l.id);
    const fresh = playing && arrived - 1 === firstIdx[l.id];
    return (
      <div key={l.id} style={{ position: "relative", marginBottom: 12 }}>
        <div style={{ position: "absolute", inset: 0, borderRadius: 20, background: dx > 0 ? C.green : dx < 0 ? C.noBg : "transparent", display: "flex", alignItems: "center", justifyContent: dx > 0 ? "flex-start" : "flex-end", padding: "0 22px", fontWeight: 700, color: dx > 0 ? C.white : C.no }}>{dx > 30 ? "Yes" : dx < -30 ? "No" : ""}</div>
        <div
          style={{ position: "relative", background: C.card, borderRadius: 20, padding: 16, boxShadow: C.sh2, border: fresh ? `2px solid ${C.green}` : `1px solid ${C.line}`, transform: `translateX(${dx}px) rotate(${dx / 40}deg)`, transition: dx === 0 ? "transform 200ms ease" : "none", touchAction: "pan-y", animation: fresh ? "arrive 500ms ease" : undefined, cursor: "grab" }}
          onPointerDown={(e: PointerEvent<HTMLDivElement>) => {
            startX.current = e.clientX;
            setDrag({ id: l.id, dx: 0 });
          }}
          onPointerMove={(e: PointerEvent<HTMLDivElement>) => {
            if (startX.current === null || drag.id !== l.id) return;
            setDrag({ id: l.id, dx: e.clientX - startX.current });
          }}
          onPointerUp={() => {
            const d = drag.id === l.id ? drag.dx : 0;
            startX.current = null;
            if (d > 90) answer(l.id, "yes");
            else if (d < -90) answer(l.id, "no");
            else {
              if (Math.abs(d) < 6) setOpen(open === l.id ? "" : l.id);
              setDrag({ id: "", dx: 0 });
            }
          }}
          onPointerLeave={() => {
            if (startX.current !== null) {
              startX.current = null;
              setDrag({ id: "", dx: 0 });
            }
          }}
        >
          <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
            <Logo src={l.src} size={34} />
            <div style={{ flex: 1, minWidth: 0, fontSize: 17, lineHeight: "24px", color: C.ink }}>
              <span style={{ fontSize: 20, marginRight: 6 }}>{l.emo}</span>
              {l.q}
            </div>
          </div>
          {open === l.id ? (
            <div style={{ marginTop: 12 }}>
              {msgs.map((m: Msg, i: number) => (
                <div key={i} style={{ background: C.bg, borderRadius: 12, padding: "8px 10px", marginBottom: 6, fontSize: 14, color: C.ink }}>
                  <div style={tiny}>{`${m.who} · ${BRAND[m.src][1]} · ${m.at}`}</div>
                  {m.txt}
                </div>
              ))}
            </div>
          ) : null}
          <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
            <button style={bigBtn(false)} onPointerDown={stop} onPointerUp={stop} onClick={() => answer(l.id, "no")}>No</button>
            <button style={bigBtn(true)} onPointerDown={stop} onPointerUp={stop} onClick={() => answer(l.id, "yes")}>Yes</button>
          </div>
        </div>
      </div>
    );
  };

  type Item = { key: string; title: string; emo: string; s: number; e: number; ok: boolean; place: string | null };
  const itemsFor = (day: string): Item[] => {
    const out: Item[] = [];
    const moved: Record<string, boolean> = {};
    visible.forEach((l: Lead) => {
      if (l.move && ans[l.id] === "yes") moved[l.move] = true;
    });
    CAL.forEach((c: Ev, i: number) => {
      if (c.date === day && !moved[c.title]) out.push({ key: "c" + i, title: c.title, emo: c.emo, s: c.s, e: c.e, ok: true, place: c.place });
    });
    visible.forEach((l: Lead) => {
      if (off(l) || ans[l.id] === "no" || l.date !== day) return;
      out.push({ key: l.id, title: l.title, emo: l.emo, s: l.s, e: l.e, ok: ans[l.id] === "yes", place: l.place });
    });
    return out.sort((a: Item, b: Item) => a.s - b.s);
  };
  const noTime = visible.filter((l: Lead) => !off(l) && ans[l.id] !== "no" && !l.date);
  const block = (it: Item) => (
    <div key={it.key} style={{ borderRadius: 14, padding: "10px 12px", marginBottom: 8, background: it.ok ? C.green : C.card, border: it.ok ? `2px solid ${C.green}` : `2px dotted ${C.dotted}`, color: it.ok ? C.white : C.ink }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
        <span style={{ fontWeight: 700, fontSize: 15 }}>{`${it.emo} ${it.title}`}</span>
        <span style={{ fontSize: 13, fontWeight: 600 }}>{`${fmt(it.s)} – ${fmt(it.e)}`}</span>
      </div>
      {it.place ? <div style={{ fontSize: 12, opacity: 0.85 }}>{it.place}</div> : null}
    </div>
  );
  const calendar = () => (
    <div>
      <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginBottom: 14, ...tiny }}>
        <span><span style={{ display: "inline-block", width: 14, height: 14, borderRadius: 4, background: C.green, verticalAlign: "middle", marginRight: 4 }} />Confirmed</span>
        <span><span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 4, border: `2px dotted ${C.dotted}`, verticalAlign: "middle", marginRight: 4 }} />Waiting on you</span>
      </div>
      {DAYS.map(([day, label]: [string, string]) => {
        const its = itemsFor(day);
        return (
          <div key={day} style={{ marginBottom: 14 }}>
            <div style={{ fontWeight: 700, fontSize: 14, color: C.ink, marginBottom: 6 }}>{label}</div>
            {its.length ? its.map((it: Item) => block(it)) : <div style={{ ...tiny, color: C.faint }}>Free</div>}
          </div>
        );
      })}
      {noTime.length ? (
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontWeight: 700, fontSize: 14, color: C.ink, marginBottom: 6 }}>No day yet</div>
          {noTime.map((l: Lead) => block({ key: l.id, title: l.title, emo: l.emo, s: 0, e: 0, ok: ans[l.id] === "yes", place: null }))}
        </div>
      ) : null}
    </div>
  );

  return (
    <div style={{ minHeight: "100vh", background: C.bg, display: "flex", justifyContent: "center", colorScheme: "light" }}>
      <style>{"@keyframes arrive { from { opacity: 0; transform: translateY(-10px) scale(0.98); } to { opacity: 1; transform: none; } }"}</style>
      <div style={{ width: "100%", maxWidth: 440, padding: "16px 14px 96px", boxSizing: "border-box" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <div>
            <div style={{ fontSize: 22, fontWeight: 800, color: C.ink }}>Your plans</div>
            <div style={tiny}>Synthetic demo, nothing is sent</div>
          </div>
          <button title="See everything that came in" onClick={() => setShowLog(true)} style={{ border: "none", background: C.card, borderRadius: 999, padding: "6px 10px", cursor: "pointer", color: C.soft, fontSize: 13, boxShadow: C.sh1 }}>{`📥 ${arrived}`}</button>
        </div>
        <div style={{ display: "flex", background: C.line, borderRadius: 999, padding: 4, marginBottom: 16 }}>
          <button style={pill(view === "decisions")} onClick={() => setView("decisions")}>{pending.length ? `Decisions (${pending.length})` : "Decisions"}</button>
          <button style={pill(view === "calendar")} onClick={() => setView("calendar")}>Calendar</button>
        </div>
        {view === "decisions" ? (
          <div>
            {pending.map((l: Lead) => card(l))}
            {pending.length === 0 && visible.length > 0 ? <div style={{ textAlign: "center", padding: "40px 0", color: C.soft, fontSize: 16 }}>🎉 All caught up</div> : null}
            {yesN || bin.length ? (
              <div style={{ display: "flex", justifyContent: "center", gap: 16, marginTop: 6, ...tiny }}>
                {yesN ? <span>{`✅ ${yesN} on your calendar`}</span> : null}
                {bin.length ? <span style={{ cursor: "pointer", textDecoration: "underline" }} onClick={() => setShowBin(true)}>{`🗑️ Bin (${bin.length})`}</span> : null}
              </div>
            ) : null}
          </div>
        ) : calendar()}
      </div>
      <div style={{ position: "fixed", bottom: 16, left: "50%", transform: "translateX(-50%)", display: "flex", gap: 4, alignItems: "center", background: C.ink, borderRadius: 999, padding: 4, boxShadow: C.sh3, zIndex: 10 }}>
        <button title={playing ? "Pause" : "Play the live demo"} onClick={() => (playing ? setPlaying(false) : arrived >= total ? start() : setPlaying(true))} style={{ border: "none", background: C.green, color: C.white, borderRadius: 999, padding: "7px 14px", fontWeight: 700, cursor: "pointer", fontSize: 13 }}>{playing ? "⏸ Pause" : arrived >= total ? "▶ Live demo" : "▶ Resume"}</button>
        <button title="Speed" onClick={() => setSpeed(speed === 1 ? 2 : speed === 2 ? 4 : 1)} style={{ border: "none", background: "transparent", color: C.white, padding: "7px 8px", cursor: "pointer", fontSize: 13 }}>{`${speed}x`}</button>
        <button title="Reset" onClick={reset} style={{ border: "none", background: "transparent", color: C.white, padding: "7px 10px", cursor: "pointer", fontSize: 13 }}>↺</button>
      </div>
      {showLog ? sheet(`Everything that came in (${arrived})`, () => setShowLog(false), (
        <div>
          {MSGS.slice(0, arrived).map((m: Msg, i: number) => ({ m, i })).reverse().map(({ m, i }: { m: Msg; i: number }) => (
            <div key={i} style={{ display: "flex", gap: 10, padding: "8px 0", borderBottom: `1px solid ${C.line}`, opacity: m.kind === "noise" ? 0.55 : 1 }}>
              <Logo src={m.src} size={26} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 6, flexWrap: "wrap" }}><span style={{ fontWeight: 600, fontSize: 13, color: C.ink }}>{m.who}</span><span style={tiny}>{m.at}</span></div>
                <div style={{ fontSize: 13, color: C.soft }}>{m.txt}</div>
                <div style={{ fontSize: 11, color: m.kind === "noise" ? C.faint : C.greenDark, marginTop: 2 }}>{m.kind === "ask" ? "question for you" : m.kind === "cancel" ? "called off, removed" : "filtered"}</div>
              </div>
            </div>
          ))}
        </div>
      )) : null}
      {showBin && bin.length ? sheet("Bin", () => setShowBin(false), (
        <div>
          {bin.map((l: Lead) => (
            <div key={l.id} style={{ display: "flex", gap: 10, alignItems: "center", padding: "8px 0", borderBottom: `1px solid ${C.line}` }}>
              <Logo src={l.src} size={26} />
              <span style={{ flex: 1, fontSize: 14, color: C.ink }}>{`${l.emo} ${l.title}`}</span>
              <button onClick={() => restore(l.id)} style={{ border: "none", background: C.bg, color: C.ink, borderRadius: 999, padding: "6px 12px", fontWeight: 600, cursor: "pointer" }}>Restore</button>
            </div>
          ))}
        </div>
      )) : null}
    </div>
  );
}
