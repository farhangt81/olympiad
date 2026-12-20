import type { ReactNode } from "react";
import { PeriodNav, Timetable, tint, type Lesson } from "./Timetable";

type Mode = "day" | "week" | "month";
export type CalendarWindow = {
  mode: Mode; anchor: string; today: string; start: string; end: string;
  days: string[]; previous: string; next: string; current: string;
};
const labels: Record<Mode, string> = { day: "روز", week: "هفته", month: "ماه" };
const currentLabels: Record<Mode, string> = { day: "امروز", week: "این هفته", month: "این ماه" };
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

export type CalendarFilters = { course?: string; olympiad?: string };

export function calendarLink(view: Mode, date: string, filters: CalendarFilters = {}) {
  return "?" + new URLSearchParams({ view, date, ...filters });
}

export function CalendarToolbar({ period, filters = {} }: { period: CalendarWindow; filters?: CalendarFilters }) {
  const title = period.mode === "month" ? monthYear.format(civil(period.anchor)) : period.mode === "day"
    ? fullDate.format(civil(period.anchor))
    : shortDate.format(civil(period.start)) + " تا " + shortDate.format(civil(period.days.at(-1)!));
  const filtered = (link: string) => {
    const query = new URLSearchParams(link);
    for (const [key, value] of Object.entries(filters)) query.set(key, value);
    return "?" + query;
  };
  return <div className="planner-tools">
    <div className="period-heading">
      <h2>{title}</h2>
      <PeriodNav previous={filtered(period.previous)} next={filtered(period.next)}
        current={filtered(period.current)} currentLabel={currentLabels[period.mode]} unit={labels[period.mode]} />
    </div>
    <nav className="view-tabs" aria-label="نمای تقویم">{(Object.keys(labels) as Mode[]).map(mode =>
      <a key={mode} href={calendarLink(mode, period.anchor, filters)}
        aria-current={mode === period.mode ? "page" : undefined}>{labels[mode]}</a>
    )}</nav>
  </div>;
}

export function CalendarGrid<T extends Lesson>({period, events, filters, actions}: {
  period: CalendarWindow; events: T[]; filters?: CalendarFilters; actions?: (item: T) => ReactNode;
}) {
  const dayLink = (day: string) => calendarLink("day", day, filters);
  if (period.mode !== "month") {
    return <Timetable days={period.days} today={period.today} events={events} dayLink={dayLink} actions={actions} />;
  }
  const month = monthYear.format(civil(period.anchor));
  const byDay = new Map<string, Lesson[]>();
  for (const event of events) {
    if (!byDay.has(event.date)) byDay.set(event.date, []);
    byDay.get(event.date)!.push(event);
  }
  return <div className="month-grid">
      {weekdays.map(name => <span className="weekday" key={name}>{name}</span>)}
      {period.days.map(day => {
        const rows = byDay.get(day) || [];
        return <a className="month-cell" href={dayLink(day)} key={day}
          data-outside={monthYear.format(civil(day)) !== month} aria-current={day === period.today ? "date" : undefined}
          aria-label={fullDate.format(civil(day)) + "، " + number.format(rows.length) + " کلاس"}>
          <b>{dayNumber.format(civil(day))}</b>
          {rows.slice(0, 2).map(row => <span key={row.seriesId + "/" + row.originalDate}
            className="month-event" data-cancelled={!!row.cancelled} style={tint(row)}>
            {row.cancelled && "لغو شده · "}{row.course || row.topic || "کلاس"}</span>)}
          {rows.length > 2 && <small>+{number.format(rows.length - 2)}</small>}
        </a>;
      })}
    </div>;
}
