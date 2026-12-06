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
type Attachment = { status: "available" | "pending" | "unavailable"; url: string | null };
type Session = {
  id: number; number: number; title: string; date: string; teacher: string; section: string;
  topic: string; videoStatus: string; lectureNote: Attachment; practice: Attachment;
};
type CourseGroup = {
  course: { id: number; name: string; semester: number }; olympiad: { id: number; name: string } | null;
  files: { id: number; number: number; title: string; url: string | null }[]; sessions: Session[];
};

function externalLink(url: string | null, label: string) {
  return url && /^https?:\/\//i.test(url)
    ? <a href={url} target="_blank" rel="noopener noreferrer">{label}</a> : null;
}

function FileStatus({ file, label }: { file: Attachment; label: string }) {
  return <li>{file.status === "available" ? externalLink(file.url, "دریافت " + label)
    : label + (file.status === "pending" ? " در انتظار بارگذاری" : " ندارد")}</li>;
}

function Materials({ groups }: { groups: CourseGroup[] }) {
  if (!groups.length) return <p>منبع آموزشی برای شما ثبت نشده است.</p>;
  return <div className="course-groups">{groups.map(group =>
    <details key={group.course.id + "/" + group.olympiad?.id} className="course-group">
      <summary>{group.course.name} · دورهٔ {digit.format(group.course.semester)}
        {group.olympiad && " · " + group.olympiad.name}</summary>
      <div className="group-body">
        {group.files.length > 0 && <section><h2>فایل‌های مهم</h2><ol className="important-files">
          {group.files.map(f => <li key={f.id}>{digit.format(f.number)} · {externalLink(f.url, f.title) ?? f.title}</li>)}
        </ol></section>}
        {group.sessions.length > 0 && <section><h2>جلسات</h2>{group.sessions.map(s =>
          <article key={s.id} className="lesson">
            <time dateTime={s.date}>{classDate.format(new Date(s.date + "T12:00:00Z"))}</time>
            <h3>{digit.format(s.number)} · {s.title}</h3>
            <p>{s.section} · {s.topic}</p><p>مدرس: {s.teacher}</p>
            <p>{s.videoStatus === "uploaded" ? "ویدیو بارگذاری شده است" : "ویدیو در حال تدوین است"}</p>
            <ul><FileStatus file={s.lectureNote} label="جزوه" /><FileStatus file={s.practice} label="تمرین" /></ul>
          </article>)}</section>}
      </div>
    </details>
  )}</div>;
}

function FeedList({ feed, page }: { feed: Feed; page: number }) {
  if (!feed.results.length) return <p>اطلاعیه‌ای برای شما ثبت نشده است.</p>;
  return <>
    <div className="feed-list">{feed.results.map(item => <article key={item.id}>
      <time dateTime={item.createdAt}>{noticeDate.format(new Date(item.createdAt))}</time>
      <p dir="auto">{item.text}</p>{externalLink(item.link, "مشاهدهٔ پیوند")}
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
      setData(null);
      setError("");
      const endpoint = screen === "materials" ? "materials/" :
        (screen === "teacher-notices" ? "teacher/notices/" : "notices/") + "?page=" + page;
      try {
        const response = await fetch("/api/v1/" + endpoint, options);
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
        if (!controller.signal.aborted) setError("دریافت اطلاعات ممکن نشد.");
      }
    }
    void load();
    return () => controller.abort();
  }, [screen, page, attempt]);

  return <div className="content-page">
    <header><a href="/">میز کار</a><h1>{titles[screen]}</h1></header>
    {error ? <div role="alert">{error} <button onClick={() => setAttempt(n => n + 1)}>تلاش مجدد</button>
      {screen !== "materials" && page !== 1 && <a href="?page=1">صفحهٔ اول</a>}</div>
    : data ? ("groups" in data ? <Materials groups={data.groups} /> : <FeedList feed={data.feed} page={page} />)
    : <p role="status">در حال دریافت اطلاعات…</p>}
  </div>;
}
