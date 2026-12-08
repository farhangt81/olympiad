import { useEffect, useState } from "react";
import { CalendarHeader, PeriodNav, Timetable, tint, type Lesson } from "./Timetable";
import "./calendar.css";

type Mode = "day" | "week" | "month";
type CalendarWindow = {
  mode: Mode; anchor: string; today: string; start: string; end: string;
  days: string[]; previous: string; next: string; current: string;
};
const labels: Record<Mode, string> = { day: "روز", week: "هفته", month: "ماه" };
const number = new Intl.NumberFormat("fa-IR", { useGrouping: false });
const weekdays = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];
const formatter = (options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("fa-IR-u-ca-persian", { ...options, timeZone: "UTC" });
const fullDate = formatter({ weekday: "long", day: "numeric", month: "long", year: "numeric" });
const monthYear = formatter({ month: "long", year: "numeric" });
const shortDate = formatter({ month: "long", day: "numeric" });
const dayNumber = formatter({ day: "numeric" });
// These are Tehran civil dates supplied by Django. Formatting at UTC noon keeps the date stable in every browser timezone.
const civil = (iso: string) => new Date(iso + "T12:00:00Z");
const url = (view: Mode, date: string) => "?" + new URLSearchParams({ view, date });
export default function Calendar({ period }: { period: CalendarWindow }) {
  const [events, setEvents] = useState<Lesson[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const refresh = () => { if (!document.hidden) setAttempt(value => value + 1); };
    const restored = (event: PageTransitionEvent) => { if (event.persisted) refresh(); };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("pageshow", restored);
    return () => {
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setFailed(false);
      setEvents(null);
      try {
        const query = new URLSearchParams({ from: period.start, to: period.end });
        const response = await fetch("/api/v1/calendar/?" + query, { signal: controller.signal, cache: "no-store" });
        if (response.status === 403 || response.status === 401) {
          window.location.replace("/account/login/?" + new URLSearchParams({ next: location.pathname + location.search }));
          return;
        }
        if (!response.ok) throw new Error();
        setEvents((await response.json()).events);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [period.start, period.end, attempt]);

  const byDay = new Map<string, Lesson[]>();
  for (const event of events || []) {
    if (!byDay.has(event.date)) byDay.set(event.date, []);
    byDay.get(event.date)!.push(event);
  }
  const month = monthYear.format(civil(period.anchor));
  const title = period.mode === "month" ? month : period.mode === "day"
    ? fullDate.format(civil(period.anchor))
    : shortDate.format(civil(period.start)) + " تا " + shortDate.format(civil(period.days.at(-1)!));

  return <div className="calendar">
    <CalendarHeader title="برنامهٔ کلاسی" />
    <div className="planner-tools"><div className="period-heading"><h2>{title}</h2>
      <PeriodNav {...period} unit={labels[period.mode]} /></div>
      <nav className="view-tabs" aria-label="نمای تقویم">{(Object.keys(labels) as Mode[]).map(mode =>
        <a key={mode} href={url(mode, period.anchor)} aria-current={mode === period.mode ? "page" : undefined}>{labels[mode]}</a>
      )}</nav>
    </div>
    {failed ? <div role="alert">دریافت برنامه ممکن نشد. <button onClick={() => setAttempt(attempt + 1)}>تلاش مجدد</button></div>
    : events === null ? <p role="status">در حال دریافت برنامه…</p>
    : period.mode === "month" ? <div className="month-grid">
      {weekdays.map(name => <span className="weekday" key={name}>{name}</span>)}
      {period.days.map(day => {
        const rows = byDay.get(day) || [];
        return <a className="month-cell" href={url("day", day)} key={day}
          data-outside={monthYear.format(civil(day)) !== month} aria-current={day === period.today ? "date" : undefined}
          aria-label={fullDate.format(civil(day)) + "، " + number.format(rows.length) + " کلاس"}>
          <b>{dayNumber.format(civil(day))}</b>
          {rows.slice(0, 2).map(row => <span key={row.seriesId + "/" + row.originalDate}
            className="month-event" style={tint(row)}>{row.course || row.topic || "کلاس"}</span>)}
          {rows.length > 2 && <small>+{number.format(rows.length - 2)}</small>}
        </a>;
      })}
    </div> : <Timetable days={period.days} today={period.today} events={events} dayLink={day => url("day", day)} />}
  </div>;
}
