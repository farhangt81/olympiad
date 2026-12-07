import { useState, type FormEvent } from "react";
import type { Config } from "./StaffCalendar";
import type { Choices } from "./ScheduleFields";
import { Pager, readError, useStaffData, type Page } from "./staffApi";

type Color = {
  id: number; course: number | null; course_name: string | null; semester: number | null;
  olympiad: number | null; olympiad_name: string | null; bg_color: string; version: string;
};

const defaultColor = "#E3F2FD";
function title(row: Color) {
  return [row.course_name ?? "جلسات بدون کلاس", row.semester, row.olympiad_name ?? "رنگ پیش‌فرض"].filter(v => v != null).join(" · ");
}

export default function CourseColors({config, close}: {config: Config; close: () => void}) {
  const rights = config.colorPermissions;
  const [editor, setEditor] = useState<Color | null | undefined>(undefined);
  const [deleting, setDeleting] = useState(false);
  const [value, setValue] = useState(defaultColor);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const rows = useStaffData<Page<Color>>(rights.view && editor === undefined ? config.colorsUrl + "?page=" + page : null, revision);
  const choices = useStaffData<Choices>(editor !== undefined && !deleting ? config.colorsUrl + "choices/" : null, revision);

  function open(row: Color | null, remove = false) {
    setEditor(row); setValue(row?.bg_color ?? defaultColor); setDeleting(remove);
    setConflict(false); setError(""); setStatus("");
  }
  function list() {
    setEditor(undefined); setPage(1); setRevision(n => n + 1); setConflict(false); setError("");
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || conflict || editor === undefined) return;
    const data = new FormData(event.currentTarget);
    const headers: Record<string,string> = {"Content-Type": "application/json", "X-CSRFToken": config.csrf};
    if (editor) headers["If-Match"] = '"' + editor.version + '"';
    setBusy(true); setError("");
    try {
      const response = await fetch(config.colorsUrl + (editor ? editor.id + "/" : ""), {
        method: deleting ? "DELETE" : editor ? "PUT" : "POST", headers,
        body: deleting ? undefined : JSON.stringify({course: data.get("course") === "unassigned" ? null : data.get("course"), olympiad: data.get("olympiad") || null, bg_color: value}),
      });
      if (!response.ok) {
        setConflict(response.status === 412 || response.status === 404);
        setError(Object.values(await readError(response)).flat().join(" / ")); return;
      }
      setStatus(deleting ? "رنگ حذف شد." : "رنگ ذخیره شد."); list();
    } catch { setError("ارتباط با سامانه برقرار نشد."); }
    finally { setBusy(false); }
  }
  const loadError = editor === undefined ? rows.error : choices.error;
  return <section className="staff-card">
    <h2>رنگ کلاس‌ها</h2>
    {status && <p role="status">{status}</p>}
    {loadError && <p role="alert">{loadError} <button type="button" onClick={() => setRevision(n => n + 1)}>تلاش مجدد</button></p>}
    {editor === undefined ? <>
      <div className="staff-actions">
        {rights.add && <button onClick={() => open(null)}>افزودن رنگ</button>}
        {(config.permissions.view || config.permissions.add) && <button className="secondary" onClick={close}>بازگشت به تقویم</button>}
      </div>
      {rights.view && (rows.data ? <>
        {!rows.data.count && <p>رنگی ثبت نشده است.</p>}
        <ul className="staff-rows">{rows.data.results.map(row => <li key={row.id}>
          <div><strong>{title(row)}</strong><span><i className="course-swatch" style={{backgroundColor: row.bg_color}} /> <bdi>{row.bg_color}</bdi></span></div>
          <div className="staff-actions">
            {rights.change && <button className="secondary" onClick={() => open(row)}>ویرایش رنگ</button>}
            {rights.delete && <button className="secondary" onClick={() => open(row, true)}>حذف رنگ</button>}
          </div>
        </li>)}</ul><Pager page={rows.data} number={page} move={setPage} />
      </> : !loadError && <p role="status">در حال دریافت رنگ‌ها…</p>)}
    </> : <form onSubmit={submit}>
      {deleting && editor ? <p>رنگ «{title(editor)}» حذف شود؟</p> : choices.data ?
        <fieldset className="material-fields" disabled={busy || conflict}>
          <label htmlFor="color-course">کلاس</label><select id="color-course" name="course" required defaultValue={editor ? editor.course ?? "unassigned" : ""}>
            <option value="" disabled>انتخاب کنید</option><option value="unassigned">جلسات بدون کلاس</option>{choices.data.courses.map(c => <option value={c.id} key={c.id}>{c.name} · {c.semester}</option>)}
          </select>
          <label htmlFor="color-subject">المپیاد</label><select id="color-subject" name="olympiad" defaultValue={editor?.olympiad ?? ""}>
            <option value="">رنگ پیش‌فرض کلاس</option>{choices.data.olympiads.map(o => <option value={o.id} key={o.id}>{o.name}</option>)}
          </select>
          <label htmlFor="calendar-color">رنگ تقویم</label>
          <input type="color" id="calendar-color" value={/^#[0-9a-f]{6}$/i.test(value) ? value : defaultColor}
            onChange={e => setValue(e.target.value.toUpperCase())} />
          <label>کد رنگ<input dir="ltr" value={value} maxLength={7} pattern="#[a-fA-F0-9]{6}" required onChange={e => setValue(e.target.value)} /></label>
        </fieldset> : !loadError && <p role="status">در حال دریافت کلاس‌ها…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="staff-actions">
        {!conflict && <button disabled={busy || (!deleting && !choices.data)}>{deleting ? "تأیید حذف رنگ" : "ذخیرهٔ رنگ"}</button>}
        <button type="button" className="secondary" disabled={busy} onClick={list}>{conflict ? "بازخوانی فهرست" : "بازگشت به فهرست"}</button>
      </div>
    </form>}
  </section>;
}
