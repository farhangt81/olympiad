import { useState, type FormEvent, type ReactNode } from "react";
import { Pager, readError, useStaffData, type Errors, type Page } from "./staffApi";
import "./staff.css";

type Config = { sessions: boolean; url: string; csrf: string; permissions: Record<"view" | "add" | "change" | "delete", boolean> };
type Choice = { id: number; name: string; semester?: number };
type Choices = { courses: Choice[]; olympiads: Choice[] };
type Row = {
  id: number; title: string; course: number; olympiad: number | null;
  number_of_session?: number; number_of_file?: number; teacher?: number; teacher_name?: string;
  section?: string; topic?: string; date_jalali?: string; video_status?: string;
  file?: string; lecture_note?: string | null; practice?: string | null;
  lecture_note_not_exist?: boolean; practice_not_exist?: boolean;
};
type AttachmentKey = "lecture_note" | "practice";
const labels: Record<string, string> = {
  title: "عنوان", course: "کلاس", olympiad: "المپیاد", teacher: "استاد", date_jalali: "تاریخ شمسی",
  number_of_session: "شماره جلسه", number_of_file: "شماره فایل", section: "مبحث", topic: "موضوع",
  video_status: "وضعیت ویدیو", lecture_note: "جزوه", practice: "تمرین", file: "فایل",
};
const videoOptions = <><option value="editing">در حال تدوین</option><option value="uploaded">بارگذاری شده</option></>;
const attachments: AttachmentKey[] = ["lecture_note", "practice"];
function choiceName(item: Choice) { return item.semester === undefined ? item.name : item.name + " · " + item.semester; }
function options(items: Choice[]) { return items.map(item => <option value={item.id} key={item.id}>{choiceName(item)}</option>); }

function Select({name, children, initial, required}: {
  name: string; children: ReactNode; initial?: string | number | null; required?: boolean;
}) {
  return <div><label htmlFor={"material-" + name}>{labels[name]}</label>
    <select name={name} id={"material-" + name} required={required} defaultValue={initial ?? ""}>{children}</select></div>;
}

function TeacherPicker({url, subject, initial}: { url: string; subject: string; initial: Choice | null }) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Choice | null>(initial);
  const params = new URLSearchParams({search, olympiad: subject, page: String(page)});
  const {data, error} = useStaffData<Page<Choice>>(url + "teachers/?" + params);
  const teachers = data?.results ?? [];
  return <fieldset><legend>استاد جلسه</legend>
    <label>جستجوی استاد<input type="search" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} /></label>
    <label htmlFor="material-teacher">استاد</label><select name="teacher" id="material-teacher" required value={selected?.id ?? ""}
      onChange={e => setSelected(teachers.find(item => item.id === Number(e.target.value)) ?? null)}>
      <option value="">انتخاب کنید</option>
      {selected && !teachers.some(t => t.id === selected.id) && <option value={selected.id}>{selected.name}</option>}
      {options(teachers)}
    </select>
    {error && <p role="alert">{error}</p>}
    {data && <Pager page={data} number={page} move={setPage} />}
  </fieldset>;
}

function attachmentStatus(row: Row | null, key: AttachmentKey) {
  if (row?.[key]) return "keep";
  const flag = key === "lecture_note" ? "lecture_note_not_exist" : "practice_not_exist";
  return row?.[flag] ? "unavailable" : "pending";
}
function AttachmentInput({name, row}: { name: AttachmentKey; row: Row | null }) {
  const [status, setStatus] = useState(attachmentStatus(row, name));
  return <fieldset><legend>{labels[name]}</legend>
    {row?.[name] && <a target="_blank" rel="noopener noreferrer" href={row[name]}>دریافت فایل فعلی</a>}
    <label htmlFor={name + "-status"}>وضعیت {labels[name]}</label>
    <select id={name + "-status"} name={name + "_status"} value={status} onChange={e => setStatus(e.target.value)}>
      {row?.[name] && <option value="keep">حفظ فایل فعلی</option>}
      <option value="upload">بارگذاری فایل جدید</option><option value="pending">در انتظار بارگذاری</option>
      <option value="unavailable">ندارد</option>
    </select>
    {status === "upload" && <label>فایل {labels[name]}<input name={name} type="file" required /></label>}
  </fieldset>;
}

function MaterialEditor({config, row, choices, close}: {
  config: Config; row: Row | null; choices: Choices; close: (saved: boolean) => void;
}) {
  const [subject, setSubject] = useState(String(row?.olympiad ?? ""));
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const order = config.sessions ? "number_of_session" : "number_of_file";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const body = new FormData(event.currentTarget);
    for (const [key, value] of Array.from(body)) {
      if (value instanceof File && !value.name) body.delete(key);
      if (row && typeof value === "string" && value === String(row[key as keyof Row] ?? "")) body.delete(key);
    }
    for (const key of attachments) {
      const status = body.get(key + "_status");
      body.delete(key + "_status");
      if (status && status !== "upload" && status !== attachmentStatus(row, key)) {
        body.set(key, ""); body.set(key + "_not_exist", String(status === "unavailable"));
      }
    }
    setBusy(true); setErrors({});
    try {
      const response = await fetch(config.url + (row ? row.id + "/" : ""), {
        method: row ? "PATCH" : "POST", headers: { "X-CSRFToken": config.csrf }, body,
      });
      if (response.ok) close(true); else setErrors(await readError(response));
    } catch { setErrors({detail: "ارتباط با سامانه برقرار نشد."}); }
    finally { setBusy(false); }
  }
  return <form className="staff-card" onSubmit={submit}>
    <h2>{row ? "ویرایش" : "افزودن"} {config.sessions ? "جلسه" : "فایل مهم"}</h2>
    <fieldset className="material-fields" disabled={busy}>
      <label>عنوان<input name="title" autoFocus required defaultValue={row?.title} /></label>
      <Select name="course" required initial={row?.course}><option value="">انتخاب کنید</option>{options(choices.courses)}</Select>
      <label htmlFor="material-olympiad">المپیاد</label>
      <select id="material-olympiad" name="olympiad" value={subject} onChange={e => setSubject(e.target.value)}>
        <option value="">عمومی</option>{options(choices.olympiads)}</select>
      <label>{labels[order]}<input name={order} inputMode="numeric" dir="ltr" required defaultValue={row?.[order]} /></label>
      {config.sessions ? <>
        <label>تاریخ شمسی<input name="date_jalali" dir="ltr" placeholder="۱۴۰۴/۰۷/۰۱" required defaultValue={row?.date_jalali} /></label>
        <TeacherPicker key={subject} url={config.url} subject={subject}
          initial={row?.teacher && subject === String(row.olympiad ?? "") ? {id:row.teacher, name:row.teacher_name!} : null} />
        <label>مبحث<input name="section" required defaultValue={row?.section} /></label>
        <label>موضوع<input name="topic" required defaultValue={row?.topic} /></label>
        <Select name="video_status" initial={row?.video_status ?? "editing"}>{videoOptions}</Select>
        {attachments.map(key => <AttachmentInput key={key} name={key} row={row} />)}
      </> : <>
        {row?.file && <a href={row.file} target="_blank" rel="noopener noreferrer">دریافت فایل فعلی</a>}
        <label>{row?.file ? "فایل جایگزین (اختیاری)" : "فایل"}<input name="file" type="file" required={!row?.file} /></label>
      </>}
    </fieldset>
    {Object.entries(errors).map(([field, messages]) => <p role="alert" className="error" key={field}>{labels[field]} {messages.toString()}</p>)}
    <div className="staff-actions"><button disabled={busy}>{busy ? "در حال ذخیره…" : "ذخیره"}</button>
      <button type="button" className="secondary" disabled={busy} onClick={() => close(false)}>انصراف</button></div>
  </form>;
}

export default function StaffMaterials({config}: {config: Config}) {
  const rights = config.permissions;
  const [editor, setEditor] = useState<Row | null | undefined>(undefined);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [retry, setRetry] = useState(0);
  const {data: choices, error: choiceError} = useStaffData<Choices>(config.url + "choices/", retry);
  const {data, error} = useStaffData<Page<Row>>(rights.view ? config.url + "?page=" + page + "&" + query : null, revision);
  const filters = new URLSearchParams(query);
  function refresh(text: string) { setMessage(text); setPage(1); setRevision(value => value + 1); }
  async function remove(row: Row) {
    if (deleting || !window.confirm("«" + row.title + "» حذف شود؟")) return;
    setDeleting(true);
    try {
      const response = await fetch(config.url + row.id + "/", {method:"DELETE", headers:{"X-CSRFToken":config.csrf}});
      if (response.ok) refresh("حذف شد."); else setMessage(Object.values(await readError(response)).flat().join(" "));
    } catch { setMessage("ارتباط با سامانه برقرار نشد."); }
    finally { setDeleting(false); }
  }
  return <div className="content-page staff-catalog">
    <header><a href="/">میز کار</a><h1>{config.sessions ? "مدیریت جلسات" : "مدیریت فایل‌های مهم"}</h1></header>
    <p role="status">{message}</p>
    {choiceError && <p role="alert">{choiceError} <button onClick={() => setRetry(n => n + 1)}>تلاش مجدد</button></p>}
    {editor !== undefined && choices ? <MaterialEditor config={config} row={editor} choices={choices} close={saved => {
      if (saved) refresh("ذخیره شد.");
      setEditor(undefined);
    }} /> : <>
      {rights.add && <button disabled={!choices} onClick={() => {setMessage(""); setEditor(null);}}>
        {config.sessions ? "افزودن جلسه" : "افزودن فایل مهم"}</button>}
      {rights.view && <>
        <form className="staff-search" onSubmit={event => {
          event.preventDefault();
          const params = new URLSearchParams();
          for (const [key, value] of new FormData(event.currentTarget)) if (value) params.set(key, String(value));
          setQuery(params.toString()); refresh("");
        }}>
          <label>جستجو<input name="search" type="search" defaultValue={filters.get("search") ?? ""} /></label>
          <Select name="course" initial={filters.get("course")}><option value="">همهٔ کلاس‌ها</option>{options(choices?.courses ?? [])}</Select>
          <Select name="olympiad" initial={filters.get("olympiad")}><option value="">همهٔ المپیادها</option>{options(choices?.olympiads ?? [])}</Select>
          {config.sessions && <>
            <Select name="video_status" initial={filters.get("video_status")}><option value="">همه</option>{videoOptions}</Select>
            {attachments.map(key => <Select key={key} name={key} initial={filters.get(key)}><option value="">همه</option>
              <option value="available">با فایل</option><option value="missing">بدون فایل</option></Select>)}
          </>}
          <button>جستجو</button>
        </form>
        {error ? <p role="alert">{error}</p> : !data ? <p role="status">در حال دریافت…</p> : <>
          {!data.count && <p>موردی پیدا نشد.</p>}
          <ul className="staff-rows">{data.results.map(row => {
            const course = choices?.courses.find(item => item.id === row.course);
            return <li key={row.id}><div>
              <strong>{row.number_of_session ?? row.number_of_file} · {row.title}</strong>
              <span>{course ? choiceName(course) : "#" + row.course} · {row.olympiad ? choices?.olympiads.find(o => o.id === row.olympiad)?.name ?? "#" + row.olympiad : "عمومی"}</span>
              {config.sessions && <>
                <span>{row.date_jalali} · {row.teacher_name}</span><span>{row.section} · {row.topic}</span>
                <span>{row.video_status === "editing" ? "ویدیو در حال تدوین" : "ویدیو بارگذاری شده"}</span>
                {attachments.map(key => <span key={key}>{row[key] ? <a href={row[key]} target="_blank" rel="noopener noreferrer">دریافت {labels[key]}</a>
                  : labels[key] + (attachmentStatus(row,key) === "unavailable" ? " ندارد" : " در انتظار بارگذاری")}</span>)}
              </>}
              {row.file && <a href={row.file} target="_blank" rel="noopener noreferrer">دریافت فایل</a>}
            </div><div className="staff-actions">
              {rights.change && <button className="secondary" disabled={!choices} onClick={() => {setMessage(""); setEditor(row);}}>ویرایش</button>}
              {rights.delete && <button className="secondary" disabled={deleting} onClick={() => remove(row)}>حذف</button>}
            </div></li>;
          })}</ul><Pager page={data} number={page} move={setPage} /></>}
      </>}
    </>}
  </div>;
}
