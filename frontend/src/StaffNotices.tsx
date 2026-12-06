import { useState, type FormEvent } from "react";
import { Pager, readError, useStaffData, type Errors, type Page } from "./staffApi";
import "./staff.css";

type Config = { teacher: boolean; url: string; csrf: string; permissions: Record<"add" | "view" | "change" | "delete", boolean> };
type Audience = { type: "broadcast" | "individual" | "group" | "unassigned"; recipient?: string; course?: number; olympiad?: number };
type Notice = { id: number; text: string; link: string | null; audience: Audience; created_at: string };
type Option = { id: number; name: string; semester?: number };
type Targets = { courses?: Option[]; olympiads: Option[] };
const labels = { broadcast: "همه", individual: "یک نفر", group: "گروه", unassigned: "بدون مخاطب" };
const dates = new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeZone: "Asia/Tehran" });
function optionLabel(value: Option) { return value.semester === undefined ? value.name : value.name + " · " + value.semester; }
function audienceLabel(a: Audience, targets: Targets | null) {
  if (a.type === "individual") return labels.individual + " · " + a.recipient;
  if (a.type !== "group") return labels[a.type];
  return ([[a.course, targets?.courses, "کلاس"], [a.olympiad, targets?.olympiads, "المپیاد"]] as const)
    .flatMap(([id, options, label]) => {
      if (!id) return [];
      const value = options?.find(item => item.id === id);
      return [label + " " + (value ? optionLabel(value) : "#" + id)];
    }).join(" · ");
}

function NoticeForm({ config, notice, targets, close }: {
  config: Config; notice: Notice | null; targets: Targets | null; close: (saved: boolean) => void;
}) {
  const [text, setText] = useState(notice?.text ?? "");
  const [link, setLink] = useState(notice?.link ?? "");
  const [audience, setAudience] = useState<Audience>(notice?.audience ?? { type: "unassigned" });
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const individual = config.teacher ? "شماره موبایل استاد" : "کد ملی دانش‌پژوه";
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (audience.type === "unassigned") { setErrors({ audience: "مخاطب را انتخاب کنید." }); return; }
    if (audience.type === "group" && !audience.course && !audience.olympiad) {
      setErrors({ audience: "حداقل یک گروه را انتخاب کنید." }); return;
    }
    const body: { text?: string; link?: string | null; audience?: Audience } = {};
    if (!notice || text !== notice.text) body.text = text;
    if (!notice || link !== (notice.link ?? "")) body.link = link || null;
    if (!notice || JSON.stringify(audience) !== JSON.stringify(notice.audience)) body.audience = audience;
    setErrors({}); setBusy(true);
    try {
      const response = await fetch(config.url + (notice ? notice.id + "/" : ""), {
        method: notice ? "PATCH" : "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": config.csrf },
        body: JSON.stringify(body),
      });
      if (response.ok) close(true); else setErrors(await readError(response));
    } catch { setErrors({ detail: "ارتباط با سامانه برقرار نشد." }); }
    finally { setBusy(false); }
  }
  function selectGroup(key: "course" | "olympiad", title: string, values: Option[]) {
    return <div><label htmlFor={"notice-" + key}>{title}</label>
      <select id={"notice-" + key} value={audience[key] ?? ""} onChange={e =>
        setAudience({ ...audience, [key]: e.target.value ? Number(e.target.value) : undefined })}>
        <option value="">انتخاب کنید</option>
        {values.map(item => <option key={item.id} value={item.id}>{optionLabel(item)}</option>)}
      </select></div>;
  }
  return <form className="staff-card notice-form" onSubmit={submit}>
    <h2>{notice ? "ویرایش اطلاعیه" : "اطلاعیهٔ جدید"}</h2>
    <label htmlFor="notice-body">متن اطلاعیه</label>
    <textarea id="notice-body" required autoFocus rows={5} value={text} onChange={e => setText(e.target.value)} />
    <label>پیوند (اختیاری)<input type="url" dir="ltr" value={link} onChange={e => setLink(e.target.value)} /></label>
    <fieldset><legend>مخاطبان اطلاعیه</legend>
      <label htmlFor="notice-scope">گیرندگان</label>
      <select id="notice-scope" required value={audience.type === "unassigned" ? "" : audience.type}
        onChange={e => setAudience({ type: e.target.value as Audience["type"] })}>
        <option value="" disabled>انتخاب کنید</option>
        <option value="individual">{individual}</option><option value="group">{config.teacher ? "المپیاد" : "کلاس یا المپیاد"}</option>
        <option value="broadcast">{config.teacher ? "همهٔ اساتید" : "همهٔ دانش‌پژوهان"}</option>
      </select>
      {audience.type === "individual" && <label>{individual}<input type="text" inputMode="numeric" dir="ltr" required
        maxLength={config.teacher ? 11 : 10} minLength={config.teacher ? 11 : 10}
        value={audience.recipient ?? ""} onChange={e => setAudience({type: "individual", recipient: e.target.value})} /></label>}
      {audience.type === "group" && <>
        {!config.teacher && selectGroup("course", "کلاس", targets?.courses ?? [])}
        {selectGroup("olympiad", "المپیاد", targets?.olympiads ?? [])}
        {!config.teacher && audience.course && audience.olympiad && <p>فقط دانش‌پژوهان همین کلاس و المپیاد اطلاعیه را می‌بینند.</p>}
      </>}
    </fieldset>
    {Object.entries(errors).map(([field, messages]) => <p role="alert" className="error" key={field}>
      {({audience: "مخاطبان", text: "متن", link: "پیوند"} as Record<string, string>)[field]} {messages.toString()}</p>)}
    <div className="staff-actions"><button disabled={busy}>{notice ? "ذخیرهٔ تغییرات" : "انتشار"}</button>
      <button type="button" className="secondary" disabled={busy} onClick={() => close(false)}>انصراف</button></div>
  </form>;
}

export default function StaffNotices({ config }: { config: Config }) {
  const rights = config.permissions;
  const [editor, setEditor] = useState<Notice | null | undefined>(undefined);
  const [search, setSearch] = useState("");
  const [scope, setScope] = useState("");
  const [course, setCourse] = useState("");
  const [olympiad, setOlympiad] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const {data: targets, error: targetError} = useStaffData<Targets>(config.url + "targets/", revision);
  const {data, error} = useStaffData<Page<Notice>>(rights.view ? config.url + "?page=" + page + "&" + query : null, revision);
  function refresh() { setPage(1); setRevision(value => value + 1); }
  async function remove(notice: Notice) {
    if (busy || !window.confirm("اطلاعیهٔ «" + notice.text.slice(0, 60) + "» حذف شود؟")) return;
    setBusy(true);
    try {
      const response = await fetch(config.url + notice.id + "/", { method: "DELETE", headers: { "X-CSRFToken": config.csrf } });
      if (response.ok) { setMessage("اطلاعیه حذف شد."); refresh(); }
      else setMessage(Object.values(await readError(response)).flat().join(" "));
    } catch { setMessage("ارتباط با سامانه برقرار نشد."); }
    finally { setBusy(false); }
  }
  return <div className="content-page staff-catalog">
    <header><a href="/">میز کار</a><h1>{config.teacher ? "انتشار اطلاعیه‌های اساتید" : "انتشار اطلاعیه‌های دانش‌پژوهان"}</h1></header>
    <p role="status">{message}</p>
    {targetError && <p role="alert">{targetError} <button type="button" onClick={refresh}>تلاش مجدد</button></p>}
    {editor !== undefined ? <NoticeForm config={config} notice={editor} targets={targets} close={saved => {
      if (saved) { setMessage(editor ? "تغییرات ذخیره شد." : "اطلاعیه منتشر شد."); refresh(); }
      setEditor(undefined);
    }} /> : <>
      {rights.add && <button onClick={() => {setMessage(""); setEditor(null);}}>اطلاعیهٔ جدید</button>}
      {rights.view && <>
        <form className="staff-search" onSubmit={e => {
          e.preventDefault();
          setQuery(new URLSearchParams({search, audience: scope, course, olympiad}).toString());
          refresh();
        }}>
          <label>جستجو در متن یا شناسهٔ مخاطب<input type="search" value={search} onChange={e => setSearch(e.target.value)} /></label>
          <div><label htmlFor="scope-filter">نوع مخاطب</label><select id="scope-filter" value={scope} onChange={e => setScope(e.target.value)}>
            <option value="">همهٔ مخاطبان</option>
            {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></div>
          {!config.teacher && <div><label htmlFor="course-filter">کلاس مخاطب</label><select id="course-filter" value={course} onChange={e => setCourse(e.target.value)}>
            <option value="">همهٔ کلاس‌ها</option>{targets?.courses?.map(item => <option key={item.id} value={item.id}>{optionLabel(item)}</option>)}
          </select></div>}
          <div><label htmlFor="subject-filter">المپیاد مخاطب</label><select id="subject-filter" value={olympiad} onChange={e => setOlympiad(e.target.value)}>
            <option value="">همهٔ المپیادها</option>{targets?.olympiads.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></div><button>جستجو</button>
        </form>
        {error ? <p role="alert">{error}</p> : !data ? <p role="status">در حال دریافت…</p> : <>
          {!data.count && <p>اطلاعیه‌ای پیدا نشد.</p>}
          <ul className="staff-rows">{data.results.map(item => <li key={item.id}><div>
            <time dateTime={item.created_at}>{dates.format(new Date(item.created_at))}</time>
            <p className="notice-text" dir="auto">{item.text}</p><span>{audienceLabel(item.audience, targets)}</span>
            {item.link && /^https?:\/\//i.test(item.link) && <a href={item.link} target="_blank" rel="noopener noreferrer">مشاهدهٔ پیوند</a>}
          </div><div className="staff-actions">
            {rights.change && <button className="secondary" onClick={() => {setMessage(""); setEditor(item);}}>ویرایش</button>}
            {rights.delete && <button className="secondary" disabled={busy} onClick={() => remove(item)}>حذف</button>}
          </div></li>)}</ul><Pager page={data} number={page} move={setPage} /></>}
      </>}
    </>}
  </div>;
}
