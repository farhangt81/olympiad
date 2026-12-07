import { useState, type FormEvent } from "react";
import { ClassInputs, RecurrenceInputs, type Choices, type Lesson } from "./ScheduleFields";
import { readError, useStaffData } from "./staffApi";
import type { Config, Item } from "./StaffCalendar";

type Series = Lesson & { course: number | null; olympiad: number | null; start_date_jalali: string;
  repeat_weekly: boolean; repeat_until_jalali: string | null; version: string };
type SubmitState = "ready" | "busy" | "conflict";
type Scope = "following" | "all" | "delete";
type Props = { config: Config; item: Item; close: (message: string, date?: string) => void };
const labels = {following: "این جلسه و جلسات بعدی", all: "کل برنامه", delete: "حذف کل برنامه"};
const persianDate = new Intl.DateTimeFormat("fa-IR-u-nu-latn", {year: "numeric", month: "2-digit", day: "2-digit", timeZone: "UTC"});

function SeriesForm({config, item, close, series, choices, scope, state, setState}: Props & {
  series: Series; choices: Choices | null; scope: Scope; state: SubmitState; setState: (next: SubmitState) => void;
}) {
  const [subject, setSubject] = useState(String(series.olympiad ?? ""));
  const [weekly, setWeekly] = useState(series.repeat_weekly);
  const busy = state === "busy";
  const conflict = state === "conflict";
  const [error, setError] = useState("");
  const following = scope === "following";
  const deleting = scope === "delete";
  const original = persianDate.format(new Date(item.originalDate + "T12:00:00Z"));
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || conflict) return;
    const values = Object.fromEntries(new FormData(event.currentTarget));
    const payload = deleting ? {version: series.version} : {...values, version: series.version,
      olympiad: subject || null, course: values.course || null, repeat_weekly: weekly,
      repeat_until_jalali: weekly && values.repeat_until_jalali || null,
      ...(following ? {original_date: item.originalDate} : {})};
    setState("busy"); setError("");
    try {
      const url = config.url + item.seriesId + (following ? "/following/" : "/");
      const response = await fetch(url, {method: deleting ? "DELETE" : following ? "POST" : "PUT",
        headers: {"Content-Type": "application/json", "X-CSRFToken": config.csrf}, body: JSON.stringify(payload)});
      if (!response.ok) {
        setState(response.status === 409 || response.status === 404 ? "conflict" : "ready");
        setError(Object.values(await readError(response)).flat().join(" / "));
        return;
      }
      close(deleting ? "برنامهٔ کلاس حذف شد." : "برنامهٔ کلاس به‌روز شد.", deleting ? "" : (await response.json()).date);
    } catch { setState("ready"); setError("ارتباط با سامانه برقرار نشد."); }
  }
  return <form onSubmit={submit}>
    <fieldset className="material-fields" disabled={busy || conflict}>
      {deleting ? <label><input type="checkbox" required className="confirm-series-delete" /> حذف تمام جلسات این برنامه، شامل جلسات جابه‌جاشده و لغوشده را تأیید می‌کنم.</label> : <>
        <p>{following ? "تغییر از تاریخ اصلی جلسه (" + original + ") اعمال می‌شود." : "ویرایش شامل جلسات گذشته و آیندهٔ این برنامه است."}
          {" "}لغوها، جابه‌جایی‌ها و مقادیر اختصاصی هر جلسه حفظ می‌شوند.</p>
        <RecurrenceInputs choices={choices} subject={subject} setSubject={setSubject} weekly={weekly} setWeekly={setWeekly}
          initialDate={following ? original : series.start_date_jalali} fixedStart={following} initialEnd={series.repeat_until_jalali}
          course={series.course} openEnded={series.repeat_weekly && !series.repeat_until_jalali} />
        <ClassInputs url={config.url} subject={subject} initial={series} keepTeacher={String(series.olympiad ?? "") === subject} />
      </>}
    </fieldset>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="staff-actions">
      {!conflict && <button disabled={busy}>{deleting ? "حذف قطعی برنامه" : "ذخیرهٔ تغییرات برنامه"}</button>}
      <button type="button" className="secondary" disabled={busy} onClick={() => close("")}>
        {conflict ? "بازخوانی تقویم" : "بازگشت به تقویم"}</button>
    </div>
  </form>;
}

export default function SeriesEditor(props: Props) {
  const {config, item, close} = props;
  const [state, setState] = useState<SubmitState>("ready");
  const [scope, setScope] = useState<Scope>(config.permissions.change ? "all" : "delete");
  const [retry, setRetry] = useState(0);
  const series = useStaffData<Series>(config.url + item.seriesId + "/", retry);
  const choices = useStaffData<Choices>(scope === "delete" ? null : config.url + "choices/", retry);
  const error = series.error || (scope !== "delete" && choices.error);
  return <section className="staff-card">
    <h2>مدیریت برنامهٔ کلاس</h2>
    <p>{[item.course, item.olympiad, series.data?.topic, series.data?.start_date_jalali].filter(Boolean).join(" · ")}</p>
    <label htmlFor="series-scope">دامنهٔ تغییر</label>
    <select id="series-scope" disabled={state !== "ready"} value={scope} onChange={e => setScope(e.target.value as Scope)}>
      {config.permissions.change && <option value="all">{labels.all}</option>}
      {config.permissions.change && <option value="following">{labels.following}</option>}
      {config.permissions.delete && <option value="delete">{labels.delete}</option>}
    </select>
    {error ? <p role="alert">{error} <button onClick={() => setRetry(n => n + 1)}>تلاش مجدد</button></p> : null}
    {series.data && (scope === "delete" || choices.data) ?
      <SeriesForm key={scope} {...props} series={series.data} choices={choices.data} scope={scope} state={state} setState={setState} /> : <>
        {!error && <p role="status">در حال دریافت برنامه…</p>}
        <button className="secondary" onClick={() => close("")}>بازگشت به تقویم</button>
      </>}
  </section>;
}
