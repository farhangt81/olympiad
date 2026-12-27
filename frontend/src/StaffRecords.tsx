import SearchSelect from "./SearchSelect";
import { asciiDigits } from "./digits";
import { useState, type FormEvent } from "react";
import { Pager, readError, useStaffData, type Errors, type Page } from "./staffApi";
import ProfileImport from "./ProfileImport";
import "./staff.css";

type Config = { teacher: boolean; url: string; csrf: string; permissions: Record<"view" | "add" | "change" | "delete", boolean> };
type Row = { id: number } & Record<string, number | string | null>;
type Choice = { id: number; name: string; semester?: number };
type Choices = { courses?: Choice[]; olympiads: Choice[] };
const labels: Record<string, string> = {
  national_code: "کد ملی", first_name: "نام", last_name: "نام خانوادگی", name: "نام و نام خانوادگی",
  course: "کلاس", olympiad: "المپیاد", year: "سال", gender: "جنسیت", grade: "پایه", education: "رشته تحصیلی",
  mobile_number: "شماره موبایل", parent_mobile_number: "موبایل اولیا", province: "استان", city: "شهر",
  school_type: "نوع مدرسه", school: "مدرسه", gmail: "ایمیل",
};
const studentGroups = [
  ["مشخصات دانش‌پژوه", ["national_code", "first_name", "last_name", "gender"]],
  ["ثبت‌نام و تحصیل", ["course", "olympiad", "year", "grade", "education", "school_type", "school"]],
  ["اطلاعات تماس", ["mobile_number", "parent_mobile_number", "gmail", "province", "city"]],
] as const;
const teacherGroups = [["مشخصات استاد", ["mobile_number", "name", "olympiad"]]] as const;
function choiceName(item: Choice) { return item.semester === undefined ? item.name : item.name + " · " + item.semester; }
function formatValue(key: string, value: Row[string], choices: Choices) {
  if (value == null || value === "") return key === "olympiad" ? "عمومی" : "—";
  if (key === "olympiad" || key === "course") {
    const list = key === "olympiad" ? choices.olympiads : choices.courses;
    const match = list?.find(item => item.id === value);
    return match ? choiceName(match) : "#" + value;
  }
  return String(value);
}
function RecordForm({config, choices, row, close}: {
  config: Config; choices: Choices; row: Row | null; close: (saved: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const identity = config.teacher ? "mobile_number" : "national_code";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const body: Record<string, string | null> = {};
    for (const [key, entry] of new FormData(event.currentTarget)) {
      const value = String(entry).trim();
      if (row && value === String(row[key] ?? "")) continue;
      body[key] = value || null;
    }
    setBusy(true); setErrors({});
    try {
      const res = await fetch(config.url + (row ? row.id + "/" : ""), {
        method: row ? "PATCH" : "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": config.csrf},
        body: JSON.stringify(body),
      });
      if (res.ok) close(true); else setErrors(await readError(res));
    } catch { setErrors({detail: "ارتباط با سامانه برقرار نشد."}); }
    finally { setBusy(false); }
  }
  return <form className="staff-card record-form" onSubmit={submit}>
    <h2>{row ? "ویرایش پرونده" : "افزودن پرونده"}</h2>
    {!row && (config.teacher
      ? <p>شماره موبایل ۱۱ رقمی استاد را وارد کنید. اگر با این شماره حسابی وجود نداشته باشد، سامانه هنگام ذخیرهٔ پرونده به‌طور خودکار حساب می‌سازد. رمز عبور حساب‌های موجود تغییر نمی‌کند.</p>
      : <p>کد ملی ۱۰ رقمی دانش‌پژوه را وارد کنید. اگر با این کد ملی حسابی وجود نداشته باشد، سامانه هنگام ذخیرهٔ پرونده به‌طور خودکار حساب می‌سازد. رمز عبور حساب‌های موجود تغییر نمی‌کند.</p>)}
    {(config.teacher ? teacherGroups : studentGroups).map(([group, fields]) => <fieldset disabled={busy} key={group}>
      <legend>{group}</legend><div className="record-fields">{fields.map(key => <div key={key}>
        <label htmlFor={"record-" + key}>{labels[key]}</label>
        {key === "course" || key === "olympiad" ?
          <SearchSelect id={"record-" + key} name={key} required={key === "course"} defaultValue={row?.[key]}
            empty={key === "course" ? "انتخاب کنید" : "عمومی"} options={key === "course" ? choices.courses : choices.olympiads} /> : <input id={"record-" + key} name={key} disabled={Boolean(row) && key === identity}
          defaultValue={row?.[key] ?? ""} required={key === identity || key === "name"}
          type={key === "gmail" ? "email" : "text"}
          onChange={key === "gmail" ? event => {
            const field = event.currentTarget;
            const normalized = asciiDigits(field.value);
            if (normalized !== field.value) field.value = normalized;
          } : undefined}
          inputMode={["year", "national_code", "mobile_number", "parent_mobile_number"].includes(key) ? "numeric" : undefined}
          maxLength={key === identity ? (config.teacher ? 11 : 10) : key.endsWith("mobile_number") ? 12 : key === "gender" ? 5 : undefined}
          aria-invalid={Boolean(errors[key])} />}
        {errors[key] && <span className="error" role="alert">{errors[key].toString()}</span>}
      </div>)}</div>
    </fieldset>)}
    {Object.entries(errors).filter(([key]) => !labels[key]).map(([key, messages]) =>
      <p className="error" key={key} role="alert">{messages.toString()}</p>)}
    <div className="staff-actions"><button disabled={busy}>ذخیره</button>
      <button type="button" className="secondary" disabled={busy} onClick={() => close(false)}>انصراف</button></div>
  </form>;
}

function RecordDetail({config, choices, id, editing, close}: {
  config: Config; choices: Choices; id: number; editing: boolean; close: (saved: boolean) => void;
}) {
  const [retry, setRetry] = useState(0);
  const {data: row, error} = useStaffData<Row>(config.url + id + "/", retry);
  if (!row) return <div>{error ? <p role="alert">{error} <button onClick={() => setRetry(n => n + 1)}>تلاش مجدد</button></p>
    : <p role="status">در حال دریافت پرونده…</p>}<button className="secondary" onClick={() => close(false)}>بازگشت</button></div>;
  if (editing) return <RecordForm config={config} row={row} choices={choices} close={close} />;
  return <section className="staff-card"><h2>جزئیات پرونده</h2>
    {(config.teacher ? teacherGroups : studentGroups).map(([group, fields]) => <section key={group}>
      <h3>{group}</h3><dl className="record-fields">{fields.map(key => <div key={key}>
        <dt>{labels[key]}</dt><dd>{formatValue(key, row[key], choices)}</dd></div>)}</dl></section>)}
    <button className="secondary" onClick={() => close(false)}>بازگشت</button></section>;
}

export default function StaffRecords({config}: {config: Config}) {
  const [importing, setImporting] = useState(false);
  const [panel, setPanel] = useState<{id: number | null; editing: boolean} | null>(null);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const [retry, setRetry] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const rights = config.permissions;
  const title = config.teacher ? "پرونده‌های اساتید" : "پرونده‌های دانش‌پژوهان";
  const {data: choices, error: choiceError} = useStaffData<Choices>(config.url + "choices/", retry);
  const {data, error} = useStaffData<Page<Row>>(rights.view && !panel && !importing ? config.url + "?page=" + page + "&" + query : null, revision);
  const filters = new URLSearchParams(query);
  function refresh(text: string) { setMessage(text); setPage(1); setRevision(n => n + 1); }
  function close(saved: boolean) { setPanel(null); if (saved) refresh("پرونده ذخیره شد."); }
  function open(id: number | null, editing: boolean) { setMessage(""); setPanel({id, editing}); }
  function name(row: Row) { return String(row.name || [row.first_name, row.last_name].filter(Boolean).join(" ") || row.national_code); }
  async function remove(row: Row) {
    if (busy || !window.confirm("پروندهٔ «" + name(row) + "» حذف شود؟")) return;
    setBusy(true);
    try {
      const res = await fetch(config.url + row.id + "/", {method: "DELETE", headers: {"X-CSRFToken": config.csrf}});
      if (res.ok) refresh("پرونده حذف شد."); else setMessage(Object.values(await readError(res)).flat().join(" "));
    } catch { setMessage("ارتباط با سامانه برقرار نشد."); }
    finally { setBusy(false); }
  }
  return <div className="content-page staff-catalog">
    <header><a href="/">میز کار</a><h1>{title}</h1></header>
    <p role="status">{message}</p>
    {choiceError && <p role="alert">{choiceError} <button onClick={() => setRetry(n => n + 1)}>تلاش مجدد</button></p>}
    {importing ? <ProfileImport url={config.url + "import/"} csrf={config.csrf} close={() => {
      setImporting(false); refresh("");
    }} /> : panel && choices ? panel.id === null ? <RecordForm config={config} choices={choices} row={null} close={close} />
      : <RecordDetail config={config} choices={choices} id={panel.id} editing={panel.editing} close={close} /> : <>
      <div className="staff-actions">
        {!config.teacher && rights.add && rights.change && <button className="secondary" onClick={() => {
          setMessage(""); setImporting(true);
        }}>ورود از اکسل</button>}
        {rights.add && <button disabled={!choices} onClick={() => open(null, true)}>افزودن پرونده</button>}
      </div>
      {rights.view && <>
        <form className="staff-search" onSubmit={event => {
          event.preventDefault();
          const params = new URLSearchParams();
          for (const [key, value] of new FormData(event.currentTarget)) if (value) params.set(key, String(value));
          setQuery(params.toString()); refresh("");
        }}>
          <label>جستجو<input name="search" type="search" defaultValue={filters.get("search") ?? ""} /></label>
          {!config.teacher && <div><label htmlFor="filter-course">کلاس</label>
            <SearchSelect id="filter-course" name="course" defaultValue={filters.get("course")}
              empty="همهٔ کلاس‌ها" options={choices?.courses} /></div>}
          <div><label htmlFor="filter-olympiad">المپیاد</label>
            <SearchSelect id="filter-olympiad" name="olympiad" defaultValue={filters.get("olympiad")}
              empty="همهٔ المپیادها" options={[{id: "none", name: "عمومی"}, ...choices?.olympiads ?? []]} /></div>
          {!config.teacher && ["grade", "gender"].map(key => <label key={key}>{labels[key]}
            <input name={key} defaultValue={filters.get(key) ?? ""} /></label>)}
          <button>جستجو</button>
        </form>
        {error ? <p role="alert">{error}</p> : !data ? <p role="status">در حال دریافت…</p> : <>
          {!data.count && <p>پرونده‌ای پیدا نشد.</p>}
          <ul className="staff-rows">{data.results.map(row => <li key={row.id}><div>
            <strong>{name(row)}</strong><span>{row.national_code ?? row.mobile_number}</span>
            {choices && <span>{row.course && formatValue("course", row.course, choices) + " · "}{formatValue("olympiad", row.olympiad, choices)}</span>}
          </div><div className="staff-actions">
            <button disabled={!choices} className="secondary" onClick={() => open(row.id, false)}>جزئیات</button>
            {rights.change && <button disabled={!choices} className="secondary" onClick={() => open(row.id, true)}>ویرایش</button>}
            {rights.delete && <button disabled={busy} className="secondary" onClick={() => remove(row)}>حذف</button>}
          </div></li>)}</ul><Pager page={data} number={page} move={setPage} /></>}
      </>}
    </>}
  </div>;
}
