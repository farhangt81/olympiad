import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

export type Lesson = {
  seriesId: number; originalDate: string; date: string; start: string; end: string;
  course: string | null; semester: number | null; olympiad: string | null; teacher: string; topic: string;
  periods: number; color: string | null; link: string | null; moved: boolean; cancelled?: boolean;
};

const dateFormat = (options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("fa-IR-u-ca-persian", { ...options, timeZone: "UTC" });
const weekday = dateFormat({ weekday: "long" });
const dayNumber = dateFormat({ day: "numeric" });
const dateLabel = dateFormat({ month: "long", day: "numeric", year: "numeric" });
const civil = (iso: string) => new Date(iso + "T12:00:00Z");
export const persian = (value: string | number) => String(value).replace(/\d/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
function minutes(clock: string) {
  return Number(clock.slice(0, 2)) * 60 + Number(clock.slice(3, 5));
}
const tehranClock = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Tehran", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const tehranDate = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" });
const timeLabel = (event: Lesson) => persian(event.start.slice(0, 5) + " – " + event.end.slice(0, 5));
const eventTitle = (event: Lesson) => [event.course, event.olympiad].filter(Boolean).join(" · ") || "کلاس";
export const tint = (event: Lesson) => ({ "--course-color": event.color || "#488d86" }) as CSSProperties;

function layout<T extends Lesson>(events: T[]) {
  const sorted = [...events].sort((a, b) => a.start.localeCompare(b.start) || b.end.localeCompare(a.end));
  const result: { event: T; lane: number; lanes: number; start: number; end: number }[] = [];
  let ends: number[] = [];
  let groupStart = 0;
  function finishGroup() {
    // Every event in a connected group shares its maximum simultaneous lane count.
    for (let i = groupStart; i < result.length; i++) result[i].lanes = ends.length;
    groupStart = result.length;
    ends = [];
  }
  for (const event of sorted) {
    const start = minutes(event.start);
    const end = Math.min(1440, Math.max(start + 1, minutes(event.end)));
    if (ends.every(value => value <= start)) finishGroup();
    let lane = ends.findIndex(value => value <= start);
    if (lane === -1) lane = ends.length;
    ends[lane] = end;
    result.push({ event, lane, lanes: 1, start, end });
  }
  finishGroup();
  return result;
}

export function CalendarHeader({ title }: { title: string }) {
  return <header className="planner-head">
    <div className="planner-brand"><span className="calendar-mark" aria-hidden="true"><svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><rect x="3.5" y="5" width="17" height="16" rx="3" /><path d="M7.5 3v4m9-4v4M4 10h16m-12 4h2m4 0h2m-8 3h2" /></svg></span><h1>{title}</h1></div>
    <div className="planner-head-actions"><a href="/">میز کار <span aria-hidden="true">←</span></a></div>
  </header>;
}

export function PeriodNav({ previous, next, current, currentLabel, unit }: {
  previous: string; next: string; current: string; currentLabel: string; unit: string;
}) {
  return <nav className="period-nav" aria-label="انتخاب بازه">
    <a className="today-link" href={current}>{currentLabel}</a>
    <a href={previous} aria-label={unit + " قبل"}><span className="previous-arrow" aria-hidden="true" /></a><a href={next} aria-label={unit + " بعد"}><span className="next-arrow" aria-hidden="true" /></a>
  </nav>;
}

function Details<T extends Lesson>({ item, close, actions }: { item: T; close: () => void; actions?: (item: T) => ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog ref={dialog} className="lesson-dialog" aria-labelledby="lesson-title" onClose={close}>
    <div className="lesson-dialog-head"><span className="course-dot" style={tint(item)} />
      <h2 id="lesson-title">{eventTitle(item)}</h2><button autoFocus onClick={() => dialog.current?.close()} aria-label="بستن">×</button></div>
    <p>{dateLabel.format(civil(item.date))} · <bdi>{timeLabel(item)}</bdi></p>
    {item.topic && <h3>{item.topic}</h3>}
    <p>مدرس: {item.teacher} · {persian(item.periods)} زنگ{item.semester != null && " · دورهٔ " + persian(item.semester)}</p>
    {item.cancelled && <p>لغو شده</p>}
    {item.moved && <p>جابه‌جا شده از {dateLabel.format(civil(item.originalDate))}</p>}
    {item.link && /^https?:\/\//i.test(item.link) && <a className="join-class" href={item.link}>ورود به کلاس</a>}
    {actions?.(item)}
  </dialog>;
}

export function Timetable<T extends Lesson>({ days, today, events, dayLink, actions }: {
  days: string[]; today: string; events: T[]; dayLink?: (day: string) => string; actions?: (item: T) => ReactNode;
}) {
  const [selected, setSelected] = useState<T | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  const nowMinutes = minutes(tehranClock.format(now));
  const start = events.reduce((hour, item) => Math.min(hour, Math.floor(minutes(item.start) / 60)), 8);
  const end = events.reduce((hour, item) => Math.max(hour, Math.ceil(Math.min(1440,
    Math.max(minutes(item.end), minutes(item.start) + 1)) / 60)), 18);
  const hours = Array.from({length: end - start}, (_, i) => start + i);
  const style = { "--days": days.length, "--hours": hours.length } as CSSProperties;
  return <>{!events.length && <p className="empty-period">کلاسی در این بازه ثبت نشده است.</p>}
    <div className="time-scroll" tabIndex={0} role="region" aria-label="جدول زمان‌بندی کلاس‌ها">
    <div className={'time-board' + (days.length > 1 ? ' full-week' : '')} style={style}>
      <div className="time-corner">ساعت</div>
      {days.map(day => <div key={day} className="time-day" data-today={day === today}>
        <span>{weekday.format(civil(day))}</span>{dayLink ? <a href={dayLink(day)} aria-label={dateLabel.format(civil(day))}>{dayNumber.format(civil(day))}</a>
        : <b>{dayNumber.format(civil(day))}</b>}
      </div>)}
      <div className="time-scale">{hours.map(hour => <span key={hour}>{persian(String(hour).padStart(2, "0") + ":00")}</span>)}</div>
      {days.map(day => <div key={day} className="time-track" data-today={day === today}>
        {day === tehranDate.format(now) && nowMinutes >= start * 60 && nowMinutes < end * 60 &&
          <span className="now-line" aria-label={"ساعت کنونی " + persian(tehranClock.format(now))}
            style={{top: (nowMinutes - start * 60) / (hours.length * 60) * 100 + "%"}} />}
        {layout(events.filter(item => item.date === day)).map(({event, lane, lanes, start: from, end: to}) =>
          <button type="button" className="time-event" key={event.seriesId + "/" + event.originalDate}
            data-cancelled={!!event.cancelled} onClick={click => { trigger.current = click.currentTarget; setSelected(event); }}
            aria-label={[eventTitle(event), timeLabel(event), event.topic, event.cancelled && "لغو شده"].filter(Boolean).join("، ")}
            style={{...tint(event), top: (from - start * 60) / (hours.length * 60) * 100 + "%",
              height: (to - from) / (hours.length * 60) * 100 + "%", insetInlineStart: lane / lanes * 100 + "%",
              width: "calc(" + 100 / lanes + "% - 3px)"}}>
            <strong>{eventTitle(event)}</strong><bdi>{timeLabel(event)}</bdi>
            <span>{event.cancelled ? "لغو شده" : event.topic || event.teacher}</span>
          </button>)}
      </div>)}
    </div>
  </div>
    {selected && <Details item={selected} close={() => { setSelected(null); trigger.current?.focus(); }} actions={actions} />}</>;
}
