import SearchSelect from "./SearchSelect";
import { useRef, useState, type FormEvent } from "react";
import "./staff.css";
import { Pager, readError, useStaffData, type Page, type Errors } from "./staffApi";

type Config = {
  course: boolean; url: string; csrf: string;
  permissions: { view: boolean; add: boolean; change: boolean; delete: boolean };
};
type Row = { id: number; name: string; semester?: number; support_course?: number | null; support_name?: string | null };
const numbers = new Intl.NumberFormat("fa-IR", { useGrouping: false });

const fields: Record<string, string> = { name: "نام", semester: "دوره", support_course: "کلاس رفع اشکال" };
function Editor({ config, row, cancel, saved }: { config: Config; row: Row | null; cancel: () => void; saved: () => void }) {
  const [name, setName] = useState(row?.name ?? "");
  const [semester, setSemester] = useState(String(row?.semester ?? ""));
  const [support, setSupport] = useState(row?.support_course ?? null);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const title = config.course ? "کلاس" : "المپیاد";
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setErrors({}); setBusy(true);
    try {
      const body = config.course ? { name, semester, support_course: support } : { name };
      const response = await fetch(config.url + (row ? row.id + "/" : ""), {
        method: row ? "PUT" : "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": config.csrf },
        body: JSON.stringify(body),
      });
      if (response.ok) saved();
      else setErrors(await readError(response));
    } catch { setErrors({ detail: "ارتباط با سامانه برقرار نشد." }); }
    finally { setBusy(false); }
  }
  return <form className="staff-card" onSubmit={submit}>
    <h2>{row ? "ویرایش " : "افزودن "}{title}</h2>
    <label>نام<input required autoFocus value={name} onChange={e => setName(e.target.value)} /></label>
    {config.course && <>
      <label>دوره<input required inputMode="numeric" pattern="-?[0-9۰-۹٠-٩]+" value={semester} onChange={e => {
        setSemester(e.target.value); setSupport(null);
      }} /></label>
      {config.permissions.view && <div>
        <label htmlFor="support-course">کلاس رفع اشکال</label>
        <SearchSelect key={semester} id="support-course" disabled={!semester} exclude={row?.id}
          remote={config.url + "?semester=" + encodeURIComponent(semester)} value={support}
          initialLabel={row?.support_name ?? ""} empty="بدون کلاس مرتبط"
          onChange={id => setSupport(id ? Number(id) : null)} />
      </div>}
    </>}
    {Object.entries(errors).map(([field, messages]) =>
      <p className="error" role="alert" key={field}>{fields[field] && fields[field] + " — "}{[messages].flat().join(" ")}</p>)}
    <div className="staff-actions"><button disabled={busy}>ذخیره</button>
      <button type="button" disabled={busy} className="secondary" onClick={cancel}>انصراف</button></div>
  </form>;
}

export default function StaffCatalog({ config }: { config: Config }) {
  const rights = config.permissions;
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  const [query, setQuery] = useState("");
  const [pageNumber, setPageNumber] = useState(1);
  const [revision, setRevision] = useState(0);
  const [editor, setEditor] = useState<Row | null | undefined>(undefined);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const { data: page, error } = useStaffData<Page<Row>>(rights.view ? config.url + "?page=" + pageNumber + "&" + query : null, revision);
  const heading = useRef<HTMLHeadingElement>(null);
  const unit = config.course ? "کلاس" : "المپیاد";
  function finish(text: string) {
    setEditor(undefined); setPageNumber(1); setRevision(value => value + 1);
    setMessage(text); heading.current?.focus();
  }
  async function remove(row: Row) {
    if (busy || !window.confirm("«" + row.name + "» حذف شود؟")) return;
    setBusy(true);
    try {
      const response = await fetch(config.url + row.id + "/", { method: "DELETE", headers: { "X-CSRFToken": config.csrf } });
      if (response.ok) finish("حذف شد.");
      else setMessage(Object.values(await readError(response)).flat().join(" "));
    } catch { setMessage("ارتباط با سامانه برقرار نشد."); }
    finally { setBusy(false); }
  }
  return <div className="content-page staff-catalog">
    <header><a href="/">میز کار</a><h1 ref={heading} tabIndex={-1}>{config.course ? "مدیریت کلاس‌ها" : "مدیریت المپیادها"}</h1></header>
    <p role="status">{message}</p>
    {editor !== undefined ? <Editor config={config} row={editor} cancel={() => setEditor(undefined)} saved={() => finish("ذخیره شد.")} /> : <>
      {rights.add && <button className="staff-add" onClick={() => { setMessage(""); setEditor(null); }}>افزودن {unit}</button>}
      {rights.view && <>
        <form className="staff-search" onSubmit={e => {
          e.preventDefault(); setQuery(new URLSearchParams({ search, semester: term }).toString());
          setPageNumber(1); setRevision(n => n + 1);
        }}>
          <label>جستجو بر اساس نام<input type="search" value={search} onChange={e => setSearch(e.target.value)} /></label>
          {config.course && <label>دوره<input inputMode="numeric" pattern="-?[0-9۰-۹٠-٩]+" value={term} onChange={e => setTerm(e.target.value)} /></label>}
          <button>جستجو</button>
        </form>
        {error ? <p className="error" role="alert">{error}</p> : !page ? <p role="status">در حال دریافت…</p> :
          <>{!page.count && <p>موردی پیدا نشد.</p>}
            <ul className="staff-rows">{page.results.map(row => <li key={row.id}><div>
              <strong>{row.name}</strong>{config.course && <span>دورهٔ {numbers.format(row.semester!)}</span>}
              {row.support_name && <span>کلاس رفع اشکال: {row.support_name}</span>}
            </div><div className="staff-actions">
              {rights.change && <button className="secondary" onClick={() => { setMessage(""); setEditor(row); }}>ویرایش</button>}
              {rights.delete && <button className="secondary" disabled={busy} onClick={() => remove(row)}>حذف</button>}
            </div></li>)}</ul>
            <Pager page={page} number={pageNumber} move={setPageNumber} /></>}
      </>}
    </>}
  </div>;
}
