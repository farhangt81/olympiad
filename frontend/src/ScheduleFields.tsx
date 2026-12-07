import TeacherPicker from "./TeacherPicker";

export type Choices = { courses: { id: number; name: string; semester: number }[]; olympiads: { id: number; name: string }[] };
export type Lesson = {
  teacher: number; teacher_name: string; topic: string; starts_at: string; ends_at: string;
  number_of_period: number; course_link: string | null;
};

export function ClassInputs({url, subject, initial, keepTeacher = true}: {
  url: string; subject: string; initial: Lesson | null; keepTeacher?: boolean;
}) {
  return <>
    <TeacherPicker key={subject} url={url} subject={subject} initial={initial && keepTeacher ? {id: initial.teacher, name: initial.teacher_name} : null} />
    <label>مبحث<input name="topic" defaultValue={initial?.topic} maxLength={200} /></label>
    <div className="record-fields">
      <label>زمان شروع<input type="time" name="starts_at" step="any" required defaultValue={initial?.starts_at} /></label>
      <label>زمان پایان<input type="time" name="ends_at" step="any" required defaultValue={initial?.ends_at} /></label>
      <label>تعداد زنگ<input type="number" name="number_of_period" min="1" max="32767" required defaultValue={initial?.number_of_period ?? 1} /></label>
    </div>
    <label>لینک کلاس<input type="url" name="course_link" dir="ltr" defaultValue={initial?.course_link ?? ""} maxLength={200} /></label>
  </>;
}

export function RecurrenceInputs({choices, subject, setSubject, weekly, setWeekly, initialDate, initialEnd,
  course, fixedStart = false, openEnded = false}: {
  choices: Choices | null; subject: string; setSubject: (s: string) => void; weekly: boolean;
  setWeekly: (b: boolean) => void; initialDate: string; initialEnd?: string | null;
  course?: number | null; fixedStart?: boolean; openEnded?: boolean;
}) {
  return <>
    <label htmlFor="schedule-course">کلاس</label><select id="schedule-course" name="course" required={course !== null} defaultValue={course ?? ""}>
      <option value="">{course === null ? "بدون کلاس" : "انتخاب کنید"}</option>
      {choices?.courses.map(c => <option key={c.id} value={c.id}>{c.name} · {c.semester}</option>)}</select>
    <label htmlFor="schedule-subject">المپیاد</label><select id="schedule-subject" value={subject} onChange={e => setSubject(e.target.value)}>
      <option value="">عمومی</option>{choices?.olympiads.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
    <label>تاریخ شروع (شمسی)<input name="start_date_jalali" dir="ltr" defaultValue={initialDate} readOnly={fixedStart} required /></label>
    <label htmlFor="schedule-repeat">تکرار</label><select id="schedule-repeat" value={weekly ? "weekly" : "once"} onChange={e => setWeekly(e.target.value === "weekly")}>
      <option value="once">یک جلسه</option><option value="weekly">هفتگی</option></select>
    {weekly && <label>آخرین تاریخ تکرار (شمسی)<input name="repeat_until_jalali" dir="ltr" defaultValue={initialEnd ?? ""}
      placeholder="۱۴۰۵/۰۹/۲۸" required={!openEnded} /></label>}
  </>;
}
