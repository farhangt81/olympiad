import { useState, type FormEvent } from "react";
import CourseColors from "./CourseColors";
import SeriesEditor from "./SeriesEditor";
import { ClassInputs, RecurrenceInputs, type Choices } from "./ScheduleFields";
import { readError, useStaffData } from "./staffApi";
import "./staff.css";
import "./calendar.css";

type Permissions = { view: boolean; change: boolean; add: boolean; delete: boolean };
export type Config = {
  window: { start: string; end: string; today: string; days: string[]; previous: string; next: string; current: string };
  permissions: Permissions; colorPermissions: Permissions; colorsUrl: string; url: string; csrf: string; classic: string;
};
export type Item = {
  date: string; originalDate: string; seriesId: number; version: string; moved: boolean; cancelled: boolean; course: string | null;
  semester: number | null; olympiad: string | null; olympiadId: number | null; teacherId: number;
  teacher: string; topic: string; start: string; end: string; periods: number; link: string | null; color: string | null;
};
const longDate = new Intl.DateTimeFormat("fa-IR", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const inputDate = new Intl.DateTimeFormat("fa-IR-u-nu-latn", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: "UTC" });
const civil = (iso: string) => new Date(iso + "T12:00:00Z");
type Operation = "edit" | "cancel" | "move" | "restore";
const operationLabels: Record<Operation, string> = {
  edit: "ویرایش جزئیات", cancel: "لغو همین جلسه", move: "جابه‌جایی جلسه", restore: "بازگردانی به تاریخ اصلی",
};
const savedMessages: Record<Operation, string> = {
  edit: "تغییر این جلسه ذخیره شد.", cancel: "این جلسه لغو شد.", move: "جلسه جابه‌جا شد.", restore: "جلسه به تاریخ اصلی بازگشت.",
};
const fieldLabels: Record<string, string> = { new_date_jalali: "تاریخ جدید", start_date_jalali: "تاریخ شروع", repeat_until_jalali: "پایان تکرار",
  course: "کلاس", olympiad: "المپیاد", teacher: "استاد", topic: "مبحث", starts_at: "زمان شروع",
  ends_at: "زمان پایان", number_of_period: "تعداد زنگ", course_link: "لینک کلاس" };

function Editor({ config, item, close }: {
  config: Config; item: Item | null; close: (message: string, date?: string) => void;
}) {
  const [subject, setSubject] = useState(String(item?.olympiadId ?? ""));
  const [operation, setOperation] = useState<Operation>(item?.cancelled ? "restore" : "edit");
  const [weekly, setWeekly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const {data: choices, error: choiceError} = useStaffData<Choices>(item ? null : config.url + "choices/", attempt);
  const initialDate = config.window.days.includes(config.window.today) ? config.window.today : config.window.start;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || conflict) return;
    const values = Object.fromEntries(new FormData(event.currentTarget));
    const payload = item
      ? {...values, version: item.version, ...(operation === "edit" ? {} : { action: operation })}
      : {...values, olympiad: subject || null, repeat_weekly: weekly};
    setSaving(true); setError("");
    try {
      const url = item ? config.url + item.seriesId + "/occurrences/" + item.originalDate + "/" : config.url;
      const response = await fetch(url, {method: item && operation === "edit" ? "PUT" : "POST", headers: {
        "Content-Type": "application/json", "X-CSRFToken": config.csrf,
      }, body: JSON.stringify(payload)});
      if (!response.ok) {
        setConflict(response.status === 409 || response.status === 404);
        const errors = await readError(response);
        setError(Object.entries(errors).map(([field, messages]) =>
          [fieldLabels[field], ...[messages].flat()].filter(Boolean).join(" · ")).join(" / "));
        return;
      }
      const date = response.status === 204 ? item?.date : (await response.json()).date;
      close(item ? savedMessages[operation] : "برنامهٔ کلاس ثبت شد.", date);
    } catch { setError("ارتباط با سامانه برقرار نشد."); }
    finally { setSaving(false); }
  }
  return <form className="staff-card" onSubmit={submit}>
    <h2>{item ? "ویرایش همین جلسه" : "افزودن برنامهٔ کلاس"}</h2>
    {item && <p>{[item.course, item.olympiad, item.topic, longDate.format(civil(item.date)), item.start.slice(0, 5)].filter(Boolean).join(" · ")}</p>}
    <fieldset className="material-fields" disabled={saving || conflict}>
      {item && !item.cancelled && <>
        <label htmlFor="schedule-operation">عملیات این جلسه</label>
        <select id="schedule-operation" value={operation} onChange={event => {
          setOperation(event.target.value as Operation); setError("");
        }}>
          <option value="edit">{operationLabels.edit}</option><option value="move">{operationLabels.move}</option>
          <option value="cancel">{operationLabels.cancel}</option>
          {item.moved && <option value="restore">{operationLabels.restore}</option>}
        </select>
      </>}
      {operation === "move" && <label>تاریخ جدید (شمسی)<input name="new_date_jalali" dir="ltr" placeholder="۱۴۰۵/۰۹/۲۸" required /></label>}
      {operation === "restore" && item && <p>جلسه با مشخصات اصلی کلاس در {longDate.format(civil(item.originalDate))} برگزار خواهد شد.</p>}
      {operation === "cancel" && <p>این جلسه از تقویم دانش‌پژوهان حذف می‌شود.</p>}
      {!item && <RecurrenceInputs choices={choices} subject={subject} setSubject={setSubject}
        weekly={weekly} setWeekly={setWeekly} initialDate={inputDate.format(civil(initialDate))} />}
      {choiceError && <p role="alert">{choiceError} <button type="button" onClick={() => setAttempt(n => n + 1)}>تلاش مجدد</button></p>}
      {operation === "edit" && <ClassInputs url={config.url} subject={subject} initial={item && {
        teacher: item.teacherId, teacher_name: item.teacher, topic: item.topic, starts_at: item.start,
        ends_at: item.end, number_of_period: item.periods, course_link: item.link,
      }} />}
    </fieldset>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="staff-actions">
      {!conflict && <button disabled={saving || (!item && !choices)}>{operation === "edit" ? "ذخیره" : operationLabels[operation]}</button>}
      <button type="button" className="secondary" disabled={saving} onClick={() => close("")}>
        {conflict ? "بازخوانی تقویم" : "بازگشت به تقویم"}</button>
    </div>
  </form>;
}

export default function StaffCalendar({config}: {config: Config}) {
  const period = config.window;
  const [colorsOpen, setColorsOpen] = useState(!config.permissions.view && !config.permissions.add);
  const [editor, setEditor] = useState<Item | null | undefined>();
  const [seriesItem, setSeriesItem] = useState<Item | null>(null);
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState("");
  const [savedDate, setSavedDate] = useState("");
  const {data, error} = useStaffData<{events: Item[]}>(config.permissions.view && !colorsOpen
    ? config.url + "?" + new URLSearchParams({from: period.start, to: period.end, include_cancelled: "1"}) : null, revision);
  function open(item: Item | null) { setMessage(""); setSavedDate(""); setEditor(item); }
  function close(text: string, date = "") {
    setEditor(undefined); setSeriesItem(null); setRevision(n => n + 1); setMessage(text); setSavedDate(date);
  }
  return <div className="content-page staff-catalog">
    <header><a href="/">میز کار</a><h1>تقویم کلاس‌ها</h1></header>
    {colorsOpen ? <CourseColors config={config} close={() => {setColorsOpen(false); setRevision(n => n + 1);}} /> : seriesItem ? <SeriesEditor config={config} item={seriesItem} close={close} /> : editor !== undefined ? <Editor config={config} item={editor} close={close} /> : <>
      {message && <p role="status">{message} {savedDate && config.permissions.view && !period.days.includes(savedDate) &&
        <a href={"?date=" + savedDate}>نمایش هفتهٔ کلاس</a>}</p>}
      <div className="calendar-tools">
        {config.permissions.view && <nav className="period-nav" aria-label="انتخاب هفته">
          <a href={period.previous}>هفتهٔ قبل</a><a href={period.current}>این هفته</a><a href={period.next}>هفتهٔ بعد</a>
        </nav>}
        {(config.colorPermissions.view || config.colorPermissions.add) && <button className="secondary" onClick={() => {setColorsOpen(true); setMessage("");}}>رنگ کلاس‌ها</button>}
        {config.permissions.add && <button onClick={() => open(null)}>افزودن برنامهٔ کلاس</button>}
      </div>
      {config.permissions.view && (error ? <p role="alert">{error} <button onClick={() => setRevision(n => n + 1)}>تلاش مجدد</button></p>
        : !data ? <p role="status">در حال دریافت برنامه…</p> : period.days.map(day => {
          const events = data.events.filter(row => row.date === day);
          return <section className="agenda-day" key={day}><h2>{longDate.format(civil(day))}</h2>
            {!events.length && <p className="empty-day">کلاسی ثبت نشده است.</p>}
            {events.map(row => <article className="class-card" key={row.seriesId + "/" + row.originalDate}
              style={{borderInlineStartColor: row.color ?? undefined}}>
              <bdi>{row.start.slice(0, 5)} – {row.end.slice(0, 5)}</bdi>
              <h3>{[row.course ?? "بدون کلاس", row.semester, row.olympiad].filter(Boolean).join(" · ")}</h3>
              <p>{row.teacher} {row.topic && " · " + row.topic}</p>
              {row.cancelled && <p><strong>لغو شده</strong></p>}
              {row.moved && <p>جابه‌جا شده از {longDate.format(civil(row.originalDate))}</p>}
              <div className="staff-actions">{config.permissions.change && <button className="secondary" onClick={() => open(row)}>{row.cancelled ? operationLabels.restore : "ویرایش همین جلسه"}</button>}
                {(config.permissions.change || config.permissions.delete) && <button className="secondary"
                  onClick={() => {setMessage(""); setSeriesItem(row);}}>مدیریت برنامهٔ کلاس</button>}
              </div>
            </article>)}
          </section>;
        }))}
      <a href={config.classic}>تقویم در مدیریت جنگو</a>
    </>}
  </div>;
}
