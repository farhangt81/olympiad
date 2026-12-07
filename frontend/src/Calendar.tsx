import { useEffect, useState } from "react";
import "./calendar.css";

type Mode = "day" | "week" | "month";
type CalendarWindow = {
  mode: Mode; anchor: string; today: string; start: string; end: string;
  days: string[]; previous: string; next: string; current: string;
};
type ClassEvent = {
  seriesId: number; originalDate: string; date: string; start: string; end: string;
  course: string; semester: number; olympiad: string | null; teacher: string; topic: string;
  periods: number; color: string | null; link: string | null; moved: boolean;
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
const clock = (value: string) => value.slice(0, 5).replace(/\d/g, digit => number.format(Number(digit)));

function Agenda({ events }: { events: ClassEvent[] }) {
  // Put simultaneous classes in separate cards within the same time group.
  const groups: ClassEvent[][] = [];
  let latestEnd = "";
  for (const event of events) {
    if (!groups.length || event.start >= latestEnd) {
      groups.push([]);
      latestEnd = event.end;
    } else if (event.end > latestEnd) {
      latestEnd = event.end;
    }
    groups[groups.length - 1].push(event);
  }
  return <div className="agenda">{groups.map(group =>
    <div className="time-group" key={group[0].start}>{group.map(item =>
      <article className="class-card" key={item.seriesId + "/" + item.originalDate}
        style={{ borderInlineStartColor: item.color || undefined }}>
        <div className="class-time"><bdi>{clock(item.start)} – {clock(item.end)}</bdi>
          {item.moved && <small>جابه‌جا شده از {shortDate.format(civil(item.originalDate))}</small>}
        </div>
        <h3>{item.course}{item.olympiad && " · " + item.olympiad}</h3>
        {item.topic && <p>{item.topic}</p>}
        <p>مدرس: {item.teacher} · {number.format(item.periods)} زنگ · دورهٔ {number.format(item.semester)}</p>
        {item.link && /^https?:\/\//i.test(item.link) && <a href={item.link}>ورود به کلاس</a>}
      </article>
    )}</div>
  )}</div>;
}

export default function Calendar({ period }: { period: CalendarWindow }) {
  const [events, setEvents] = useState<ClassEvent[] | null>(null);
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

  const byDay = new Map<string, ClassEvent[]>();
  for (const event of events || []) {
    if (!byDay.has(event.date)) byDay.set(event.date, []);
    byDay.get(event.date)!.push(event);
  }
  const month = monthYear.format(civil(period.anchor));
  const title = period.mode === "month" ? month : period.mode === "day"
    ? fullDate.format(civil(period.anchor))
    : shortDate.format(civil(period.start)) + " تا " + shortDate.format(civil(period.days.at(-1)!));

  return <div className="calendar">
    <header className="calendar-header"><a href="/">میز کار</a><h1>برنامهٔ کلاسی</h1></header>
    <div className="calendar-tools">
      <nav className="view-tabs" aria-label="نمای تقویم">{(Object.keys(labels) as Mode[]).map(mode =>
        <a key={mode} href={url(mode, period.anchor)} aria-current={mode === period.mode ? "page" : undefined}>{labels[mode]}</a>
      )}</nav>
      <div className="period-nav">
        <a href={period.previous} aria-label={labels[period.mode] + " قبل"}>→</a>
        <a href={period.current}>امروز</a>
        <a href={period.next} aria-label={labels[period.mode] + " بعد"}>←</a>
      </div>
    </div>
    <h2>{title}</h2>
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
          {rows.length > 0 && <><span className="month-count">{number.format(rows.length)} کلاس</span>
            <span className="month-colors" aria-hidden="true">{Array.from(new Set(rows.map(row => row.color))).map(color =>
              color && <i key={color} style={{backgroundColor: color}} />)}</span>
            <span className="month-topic">{rows[0].course}</span></>}
        </a>;
      })}
    </div> : <div className="agenda-days">{period.days.map(day =>
      <section key={day} className="agenda-day">
        {period.mode === "week" && <h3><a href={url("day", day)}>{fullDate.format(civil(day))}</a></h3>}
        {byDay.has(day) ? <Agenda events={byDay.get(day)!} /> : <p className="empty-day">کلاسی برای این روز ثبت نشده است.</p>}
      </section>
    )}</div>}
  </div>;
}
