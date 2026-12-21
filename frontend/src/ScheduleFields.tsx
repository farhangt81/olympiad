import SearchSelect from "./SearchSelect";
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
      <label>زمان شروع<input dir="ltr" placeholder="۰۹:۳۰" name="starts_at" required defaultValue={initial?.starts_at} /></label>
      <label>زمان پایان<input dir="ltr" placeholder="۰۹:۳۰" name="ends_at" required defaultValue={initial?.ends_at} /></label>
      <label>تعداد زنگ<input inputMode="numeric" name="number_of_period" pattern="[0-9۰-۹٠-٩]+" required defaultValue={initial?.number_of_period ?? 1} /></label>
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
    <label htmlFor="schedule-course">کلاس</label>
    <SearchSelect id="schedule-course" name="course" required={course !== null} defaultValue={course}
      empty={course === null ? "بدون کلاس" : "انتخاب کنید"} options={choices?.courses} />
    <label htmlFor="schedule-subject">المپیاد</label>
    <SearchSelect id="schedule-subject" value={subject} onChange={setSubject} empty="عمومی" options={choices?.olympiads} />
    <label htmlFor="schedule-repeat">تکرار</label><select id="schedule-repeat" value={weekly ? "weekly" : "once"} onChange={e => setWeekly(e.target.value === "weekly")}>
      <option value="once">یک جلسه</option><option value="weekly">هفتگی</option></select>
    {weekly && <label>آخرین تاریخ تکرار (شمسی)<input name="repeat_until_jalali" dir="ltr" defaultValue={initialEnd ?? ""}
      placeholder="۱۴۰۵/۰۹/۲۸" required={!openEnded} /></label>}
  </>;
}
