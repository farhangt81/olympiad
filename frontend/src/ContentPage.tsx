import { useEffect, useState } from "react";
import "./content.css";

export type Screen = "notices" | "teacher-notices" | "materials";
const titles = {
  notices: "اطلاعیه‌های دانش‌پژوهان",
  "teacher-notices": "اطلاعیه‌های اساتید",
  materials: "جلسات و منابع آموزشی",
};
const digit = new Intl.NumberFormat("fa-IR", { useGrouping: false });
const noticeDate = new Intl.DateTimeFormat("fa-IR", {
  dateStyle: "long", timeStyle: "short", timeZone: "Asia/Tehran",
});
const classDate = new Intl.DateTimeFormat("fa-IR", { dateStyle: "long", timeZone: "UTC" });
type Notice = { id: number; text: string; createdAt: string; link: string | null };
type Feed = { results: Notice[]; next: string | null; previous: string | null; count: number };
type Attachment = { status: "available" | "pending" | "unavailable" | "missing"; url: string | null };
type Session = {
  id: number; number: number; title: string; date: string; teacher: string; section: string;
  topic: string; videoStatus: string; lectureNote: Attachment; practice: Attachment;
};
type CourseGroup = {
  course: { id: number; name: string; semester: number }; olympiad: { id: number; name: string } | null;
  files: { id: number; number: number; title: string; url: string | null }[]; sessions: Session[];
};

function Download({ url, label, context }: { url: string | null; label: string; context: string }) {
  if (!url || !/^(?:https?:\/\/|\/(?![\/\\]))/i.test(url)) {
    return <span className="file-state">{label} در دسترس نیست</span>;
  }
  return <a className="material-download" href={url} target="_blank" rel="noopener noreferrer"
    aria-label={"دریافت " + label + "، " + context}>
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" />
    </svg>
    دریافت {label}
  </a>;
}

function FileStatus({ file, label, context }: { file: Attachment; label: string; context: string }) {
  if (file.status === "available" || file.status === "missing") return <Download url={file.url} label={label} context={context} />;
  return <span className="file-state">{label} {file.status === "pending" ? "در انتظار بارگذاری" : "ندارد"}</span>;
}

function SessionList({ sessions }: { sessions: Session[] }) {
  return <table className="session-list" aria-label="جلسات">
    <thead><tr>
      <th scope="col">جلسه و تاریخ</th><th scope="col">مبحث و موضوع</th><th scope="col">مدرس</th>
      <th scope="col">وضعیت ویدیو</th><th scope="col">جزوه</th><th scope="col">تمرین</th>
    </tr></thead>
    <tbody>{sessions.map(session => {
      const title = digit.format(session.number) + " · " + session.title;
      const uploaded = session.videoStatus === "uploaded";
      return <tr key={session.id}>
        <th scope="row">{title}
          <time dateTime={session.date}>{classDate.format(new Date(session.date + "T12:00:00Z"))}</time>
        </th>
        <td className="lesson-topic">
          {session.section && <strong>{session.section}</strong>}
          {session.topic && <span>{session.topic}</span>}
        </td>
        <td className="lesson-teacher"><span className="mobile-label">مدرس </span>{session.teacher}</td>
        <td className="lesson-video">
          <span data-uploaded={uploaded}><span className="mobile-label">ویدیو </span>{uploaded ? "بارگذاری شده" : "در حال تدوین"}</span>
        </td>
        <td><FileStatus file={session.lectureNote} label="جزوه" context={title} /></td>
        <td><FileStatus file={session.practice} label="تمرین" context={title} /></td>
      </tr>;
    })}</tbody>
  </table>;
}

function Materials({ groups }: { groups: CourseGroup[] }) {
  if (!groups.length) return <p>منبع آموزشی برای شما ثبت نشده است.</p>;
  return <div className="course-groups">{groups.map(group =>
    <details key={group.course.id + "/" + group.olympiad?.id} className="course-group">
      <summary>
        <span>{group.course.name}{group.olympiad && " · " + group.olympiad.name}</span>
        <span className="course-term">دورهٔ {digit.format(group.course.semester)}</span>
        <span className="course-count">{[group.sessions.length && digit.format(group.sessions.length) + " جلسه",
          group.files.length && digit.format(group.files.length) + " فایل مهم"].filter(Boolean).join(" · ")}</span>
      </summary>
      <div className="group-body">
        {group.files.length > 0 && <section><h2>فایل‌های مهم</h2><ol className="important-files">
          {group.files.map(f => <li key={f.id}>
            <span>{digit.format(f.number)} · {f.title}</span>
            <Download url={f.url} label="فایل" context={f.title} />
          </li>)}
        </ol></section>}
        {group.sessions.length > 0 && <section><h2>جلسات</h2><SessionList sessions={group.sessions} /></section>}
      </div>
    </details>
  )}</div>;
}

function FeedList({ feed, page }: { feed: Feed; page: number }) {
  if (!feed.results.length) return <p>اطلاعیه‌ای برای شما ثبت نشده است.</p>;
  return <>
    <div className="feed-list">{feed.results.map(item => <article key={item.id}>
      <div className="notice-meta">
        <time dateTime={item.createdAt}>{noticeDate.format(new Date(item.createdAt))}</time>
        {item.link && /^https?:\/\//i.test(item.link) &&
          <a href={item.link} target="_blank" rel="noopener noreferrer">مشاهدهٔ پیوند <span aria-hidden="true">↗</span></a>}
      </div>
      <p dir="auto">{item.text}</p>
    </article>)}</div>
    {(feed.previous || feed.next) && <nav className="feed-pages" aria-label="صفحه‌های اطلاعیه">
      {feed.previous && <a href={"?page=" + (page - 1)}>صفحهٔ قبل</a>}
      <span>صفحهٔ {digit.format(page)}</span>
      {feed.next && <a href={"?page=" + (page + 1)}>صفحهٔ بعد</a>}
    </nav>}
  </>;
}

type Content = { feed: Feed } | { groups: CourseGroup[] };
export default function ContentPage({ screen }: { screen: Screen }) {
  const page = Number(new URLSearchParams(location.search).get("page") || "1");
  const [data, setData] = useState<Content | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const refresh = () => { if (!document.hidden) setAttempt(value => value + 1); };
    const restored = (event: PageTransitionEvent) => { if (event.persisted) refresh(); };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("pageshow", restored);
    return () => {
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal, cache: "no-store" as const };
    async function load() {
      // Keep open courses and scroll position while revalidating after a download.
      setError("");
      const endpoint = screen === "materials" ? "materials/" :
        (screen === "teacher-notices" ? "teacher/notices/" : "notices/") + "?page=" + page;
      try {
        const response = await fetch("/api/v1/" + endpoint, options);
        if (controller.signal.aborted) return;
        if (!response.ok) setData(null);
        if (response.status === 403 || response.status === 401) {
          const info = await fetch("/api/v1/session/", options);
          if (info.ok && !(await info.json()).authenticated) {
            location.replace("/account/login/?" + new URLSearchParams({ next: location.pathname + location.search }));
          } else {
            setError("شما به این بخش دسترسی ندارید.");
          }
          return;
        }
        if (response.status === 404) { setError("این صفحه پیدا نشد."); return; }
        if (!response.ok) throw new Error();
        const body = await response.json();
        if (!controller.signal.aborted) setData(screen === "materials" ? { groups: body.groups } : { feed: body });
      } catch {
        if (!controller.signal.aborted) {
          setData(null);
          setError("دریافت اطلاعات ممکن نشد.");
        }
      }
    }
    void load();
    return () => controller.abort();
  }, [screen, page, attempt]);

  return <div className={screen === "materials" ? "content-page materials-page" : "content-page notices-page"}>
    <header><a href="/">میز کار</a><h1>{titles[screen]}</h1></header>
    {error ? <div role="alert">{error} <button onClick={() => setAttempt(n => n + 1)}>تلاش مجدد</button>
      {screen !== "materials" && page !== 1 && <a href="?page=1">صفحهٔ اول</a>}</div>
    : data ? ("groups" in data ? <Materials groups={data.groups} /> : <FeedList feed={data.feed} page={page} />)
    : <p role="status">در حال دریافت اطلاعات…</p>}
  </div>;
}
