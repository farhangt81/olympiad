import { useState } from "react";
import { Pager, useStaffData, type Page } from "./staffApi";

type Choice = { id: number; name: string };

export default function TeacherPicker({url, subject, initial}: { url: string; subject: string; initial: Choice | null }) {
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
      {teachers.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
    </select>
    {error && <p role="alert">{error}</p>}
    {data && <Pager page={data} number={page} move={setPage} />}
  </fieldset>;
}
