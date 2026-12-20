import { useEffect, useState } from "react";
import { CalendarHeader, type Lesson } from "./Timetable";
import { CalendarGrid, CalendarToolbar, type CalendarWindow } from "./CalendarViews";
import "./calendar.css";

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

  return <div className="calendar">
    <CalendarHeader title="برنامهٔ کلاسی" />
    <CalendarToolbar period={period} />
    {failed ? <div role="alert">دریافت برنامه ممکن نشد. <button onClick={() => setAttempt(attempt + 1)}>تلاش مجدد</button></div>
    : events === null ? <p role="status">در حال دریافت برنامه…</p>
    : <CalendarGrid period={period} events={events} />}
  </div>;
}
