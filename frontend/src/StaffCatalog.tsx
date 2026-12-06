import { useEffect, useRef, useState, type FormEvent } from "react";
import "./staff.css";

type Config = {
  course: boolean; url: string; csrf: string;
  permissions: { view: boolean; add: boolean; change: boolean; delete: boolean };
};
type Row = { id: number; name: string; semester?: number; support_course?: number | null; support_name?: string | null };
type Page = { count: number; results: Row[]; next: string | null; previous: string | null };
type Errors = Record<string, string | string[]>;
const numbers = new Intl.NumberFormat("fa-IR", { useGrouping: false });

async function readError(response: Response): Promise<Errors> {
  if (response.status === 403) return { detail: "دسترسی یا نشست شما تغییر کرده است. صفحه را دوباره باز کنید." };
  const error = await response.json().catch(() => null);
  return error && typeof error === "object" ? error : { detail: "درخواست انجام نشد." };
}

function useCatalogList(url: string | null, revision = 0) {
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setPage(null);
    setError("");
    if (url) {
      (async () => {
        const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error(Object.values(await readError(response)).flat().join(" "));
        const result = await response.json();
        if (!controller.signal.aborted) setPage(result);
      })().catch(error => {
        if (!controller.signal.aborted) setError(error instanceof TypeError ? "ارتباط با سامانه برقرار نشد." : error.message);
      });
    }
    return () => controller.abort();
  }, [url, revision]);
  return { page, error };
}

function SupportPicker({ config, semester, row, selected, onChange }: {
  config: Config; semester: string; row: Row | null; selected: number | null; onChange: (id: number | null) => void;
}) {
  const [query, setQuery] = useState("");
  const [pageNumber, setPageNumber] = useState(1);
  const params = new URLSearchParams({ semester, search: query, page: String(pageNumber) });
  const { page, error } = useCatalogList(semester && config.permissions.view ? config.url + "?" + params : null);
  const options = page?.results.filter(item => item.id !== row?.id) ?? [];
  const [chosenLabel, setChosenLabel] = useState(row?.support_name || "");
  return <fieldset><legend>کلاس رفع اشکال</legend>
    <label>جستجو در کلاس‌های این دوره<input type="search" value={query} disabled={!semester}
      onChange={e => { setQuery(e.target.value); setPageNumber(1); }} /></label>
    <label htmlFor="support-course">کلاس مرتبط</label>
    <select id="support-course" value={selected ?? ""} onChange={e => {
      onChange(e.target.value ? Number(e.target.value) : null);
      setChosenLabel(e.target.selectedOptions[0].text);
    }}>
      <option value="">بدون کلاس مرتبط</option>
      {selected && !options.some(item => item.id === selected) && <option value={selected}>{chosenLabel}</option>}
      {options.map(item => <option value={item.id} key={item.id}>{item.name} (#{item.id})</option>)}
    </select>
    {error && <p role="alert">{error}</p>}
    {page && <Pager page={page} number={pageNumber} move={setPageNumber} />}
  </fieldset>;
}

function Pager({ page, number, move }: { page: Page; number: number; move: (n: number) => void }) {
  if (!page.next && !page.previous) return null;
  return <div className="staff-actions">
    <button type="button" className="secondary" disabled={!page.previous} onClick={() => move(number - 1)}>قبل</button>
    <span>صفحهٔ {numbers.format(number)}</span>
    <button type="button" className="secondary" disabled={!page.next} onClick={() => move(number + 1)}>بعد</button>
  </div>;
}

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
      <label>دوره<input required type="number" step="1" value={semester} onChange={e => {
        setSemester(e.target.value); setSupport(null);
      }} /></label>
      {config.permissions.view && <SupportPicker key={semester} config={config} semester={semester} row={row}
        selected={support} onChange={setSupport} />}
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
  const { page, error } = useCatalogList(rights.view ? config.url + "?page=" + pageNumber + "&" + query : null, revision);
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
          {config.course && <label>دوره<input type="number" value={term} onChange={e => setTerm(e.target.value)} /></label>}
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
