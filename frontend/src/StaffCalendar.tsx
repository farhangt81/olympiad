import { useState, type FormEvent } from "react";
import CourseColors from "./CourseColors";
import SeriesEditor from "./SeriesEditor";
import { ClassInputs, RecurrenceInputs, type Choices } from "./ScheduleFields";
import { readError, useStaffData } from "./staffApi";
import "./staff.css";
import { CalendarHeader, persian, type Lesson } from "./Timetable";
import { CalendarGrid, CalendarToolbar, calendarLink, type CalendarFilters, type CalendarWindow } from "./CalendarViews";
import "./calendar.css";

type Permissions = { view: boolean; change: boolean; add: boolean; delete: boolean };
export type Config = {
  window: CalendarWindow;
  filters: CalendarFilters;
  permissions: Permissions; colorPermissions: Permissions; colorsUrl: string; url: string; csrf: string; classic: string;
};
export type Item = Lesson & {
  version: string; cancelled: boolean; olympiadId: number | null; teacherId: number;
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

function ScheduleFilters({config}: {config: Config}) {
  const {window: period, filters} = config;
  const [attempt, setAttempt] = useState(0);
  const {data, error} = useStaffData<Choices>(config.url + "choices/", attempt);
  function change(key: keyof CalendarFilters, value: string) {
    const next = {...filters};
    if (value) next[key] = value;
    else delete next[key];
    window.location.assign(calendarLink(period.mode, period.anchor, next));
  }
  return <div className="schedule-filters" role="group" aria-label="فیلتر برنامه">
    <label>کلاس
      <select name="course" value={filters.course ?? ""} disabled={!data} onChange={e => change("course", e.target.value)}>
        <option value="">همهٔ کلاس‌ها</option>
        {filters.course && !data?.courses.some(c => String(c.id) === filters.course) &&
          <option value={filters.course}>کلاس {persian(filters.course)}</option>}
        {data?.courses.map(c => <option key={c.id} value={c.id}>{c.name} · {persian(c.semester)}</option>)}
      </select>
    </label>
    <label>المپیاد
      <select name="olympiad" value={filters.olympiad ?? ""} disabled={!data} onChange={e => change("olympiad", e.target.value)}>
        <option value="">همهٔ المپیادها</option>
        {filters.olympiad && !data?.olympiads.some(o => String(o.id) === filters.olympiad) &&
          <option value={filters.olympiad}>المپیاد {persian(filters.olympiad)}</option>}
        {data?.olympiads.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}
      </select>
    </label>
    {(filters.course || filters.olympiad) &&
      <a href={calendarLink(period.mode, period.anchor)}>حذف فیلترها</a>}
    {error && <p role="alert">{error} <button onClick={() => setAttempt(n => n + 1)}>تلاش مجدد</button></p>}
  </div>;
}

function Editor({ config, item, close }: {
  config: Config; item: Item | null; close: (message: string, date?: string) => void;
}) {
  const [subject, setSubject] = useState(String(item ? item.olympiadId ?? "" : config.filters.olympiad ?? ""));
  const [operation, setOperation] = useState<Operation>(item?.cancelled ? "restore" : "edit");
  const [weekly, setWeekly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const {data: choices, error: choiceError} = useStaffData<Choices>(item ? null : config.url + "choices/", attempt);
  const initialDate = config.window.anchor;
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
      {!item && choices && <RecurrenceInputs choices={choices}
        course={config.filters.course ? Number(config.filters.course) : undefined} subject={subject} setSubject={setSubject}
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
    ? config.url + "?" + new URLSearchParams({from: period.start, to: period.end, include_cancelled: "1", ...config.filters}) : null, revision);
  function open(item: Item | null) { setMessage(""); setSavedDate(""); setEditor(item); }
  function close(text: string, date = "") {
    setEditor(undefined); setSeriesItem(null); setRevision(n => n + 1); setMessage(text); setSavedDate(date);
  }
  return <div className="calendar staff-catalog">
    <CalendarHeader title="تقویم کلاس‌ها" />
    {colorsOpen ? <CourseColors config={config} close={() => {setColorsOpen(false); setRevision(n => n + 1);}} /> : seriesItem ? <SeriesEditor config={config} item={seriesItem} close={close} /> : editor !== undefined ? <Editor config={config} item={editor} close={close} /> : <>
      {message && <p role="status">{message} {savedDate && config.permissions.view && !period.days.includes(savedDate) &&
        <a href={calendarLink(period.mode, savedDate, config.filters)}>نمایش تاریخ کلاس</a>}</p>}
      {config.permissions.view && <CalendarToolbar period={period} filters={config.filters} />}
      <div className="schedule-controls">
        {config.permissions.view && <ScheduleFilters config={config} />}
        <div className="staff-actions">
        {(config.colorPermissions.view || config.colorPermissions.add) && <button className="secondary" onClick={() => {setColorsOpen(true); setMessage("");}}>رنگ کلاس‌ها</button>}
        {config.permissions.add && <button onClick={() => open(null)}>افزودن برنامهٔ کلاس</button>}
        </div>
      </div>
      {config.permissions.view && (error ? <p role="alert">{error} <button onClick={() => setRevision(n => n + 1)}>تلاش مجدد</button></p>
        : !data ? <p role="status">در حال دریافت برنامه…</p> : <CalendarGrid period={period} filters={config.filters} events={data.events} actions={row =>
          <div className="staff-actions">{config.permissions.change && <button className="secondary" onClick={() => open(row)}>
            {row.cancelled ? operationLabels.restore : "ویرایش همین جلسه"}</button>}
            {(config.permissions.change || config.permissions.delete) && <button className="secondary" onClick={() => {
              setMessage(""); setSeriesItem(row);
            }}>مدیریت برنامهٔ کلاس</button>}</div>} />)}
      <a href={config.classic}>تقویم در مدیریت جنگو</a>
    </>}
  </div>;
}
