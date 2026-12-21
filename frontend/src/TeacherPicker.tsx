import SearchSelect from "./SearchSelect";

type Choice = { id: number; name: string };

export default function TeacherPicker({url, subject, initial}: { url: string; subject: string; initial: Choice | null }) {
  const params = new URLSearchParams({olympiad: subject});
  return <div>
    <label htmlFor="material-teacher">استاد جلسه</label>
    <SearchSelect id="material-teacher" name="teacher" required remote={url + "teachers/?" + params}
      defaultValue={initial?.id} initialLabel={initial?.name} empty="انتخاب استاد" />
  </div>;
}
