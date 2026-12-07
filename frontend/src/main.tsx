import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import logo from "../../static_css/logo/logo.png";
import "./portal.css";
import ContentPage, { type Screen } from "./ContentPage";
import Calendar from "./Calendar";
import StaffNotices from "./StaffNotices";
import StaffMaterials from "./StaffMaterials";
import StaffRecords from "./StaffRecords";
import StaffCalendar from "./StaffCalendar";
import StaffCatalog from "./StaffCatalog";

type Session = {
  authenticated: boolean;
  csrfToken: string;
  navigation: { href: string; label: string }[];
};

const root = document.getElementById("root")!;
const endpoint = "/api/v1/session/";
const loginPage = root.dataset.portalPage === "login";

function Portal() {
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const posting = useRef(false);

  const inspect = useCallback(async () => {
    if (posting.current) return;
    const current = ++generation.current;
    try {
      const response = await fetch(endpoint, { cache: "no-store" });
      if (!response.ok) throw new Error();
      const state: Session = await response.json();
      if (current !== generation.current) return;
      if (loginPage && state.authenticated) {
        window.location.replace(root.dataset.next || "/");
      } else if (!loginPage && !state.authenticated) {
        window.location.replace("/account/login/");
      } else {
        setSession(state);
      }
    } catch {
      if (current === generation.current) setError("بررسی وضعیت ورود ممکن نشد. دوباره تلاش کنید.");
    }
  }, []);

  useEffect(() => {
    void inspect();
    const refresh = () => { if (!document.hidden) void inspect(); };
    const restore = (event: PageTransitionEvent) => { if (event.persisted) refresh(); };
    window.addEventListener("pageshow", restore);
    document.addEventListener("visibilitychange", refresh);
    const timer = window.setInterval(refresh, 60_000);
    return () => {
      ++generation.current;
      clearInterval(timer);
      window.removeEventListener("pageshow", restore);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [inspect]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || posting.current) return;
    const signingIn = !session.authenticated;
    const data = Object.fromEntries(new FormData(event.currentTarget));
    posting.current = true;
    ++generation.current;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(endpoint + (signingIn ? "login/" : "logout/"), {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": session.csrfToken },
        body: JSON.stringify(data),
      });
      if (response.status === 403) {
        posting.current = false;
        await inspect();
        setError("وضعیت نشست تغییر کرده است. دوباره تلاش کنید.");
        return;
      }
      if (!response.ok) {
        setError(response.status === 400 ? "نام کاربری یا رمز عبور صحیح نیست." : "درخواست انجام نشد. دوباره تلاش کنید.");
        return;
      }
      if (signingIn) {
        window.location.replace(root.dataset.next || "/");
      } else {
        window.location.replace("/account/login/");
      }
    } catch {
      setError("ارتباط با سامانه برقرار نشد. دوباره تلاش کنید.");
    } finally {
      posting.current = false;
      setBusy(false);
    }
  }

  return <div className="portal">
    <aside className="identity" aria-label="المپیاد طلایی‌ها">
      <div className="brand"><img src={logo} alt="" /><span>المپیاد طلایی‌ها</span></div>
      <div className="diagram" aria-hidden="true"><i /><i /><i /><b /></div>
    </aside>
    <section className="workspace">
      <div className="panel">
        <h1>{loginPage ? "ورود به سامانه" : "میز کار"}</h1>
        {error && <p className="error" role="alert">{error}</p>}
        {!session ? <div role="status">{error
          ? <button onClick={() => { setError(""); void inspect(); }}>تلاش مجدد</button>
          : "در حال بررسی نشست…"}</div>
        : session.authenticated ? <>
          <nav aria-label="بخش‌های سامانه">{session.navigation.map(item =>
            <a href={item.href} key={item.href}>{item.label}<span aria-hidden="true">←</span></a>
          )}</nav>
          <form onSubmit={submit}><button className="secondary" disabled={busy}>خروج از حساب</button></form>
        </> : <form onSubmit={submit}>
          <label htmlFor="username">نام کاربری</label>
          <input id="username" name="username" autoComplete="username" dir="auto" required maxLength={150} />
          <label htmlFor="password">رمز عبور</label>
          <input id="password" name="password" type="password" autoComplete="current-password" dir="auto" required />
          <button type="submit" disabled={busy}>{busy ? "در حال ورود…" : "ورود به حساب"}</button>
        </form>}
      </div>
    </section>
  </div>;
}

const schedule = document.getElementById("staff-schedule");
const calendar = document.getElementById("calendar-window");
const records = document.getElementById("staff-records");
const materials = document.getElementById("staff-materials");
const publishing = document.getElementById("staff-publishing");
const catalog = document.getElementById("staff-catalog");
const screen = root.dataset.screen as Screen | undefined;
const app = screen ? <ContentPage screen={screen} /> : <Portal />;
createRoot(root).render(schedule ? <StaffCalendar config={JSON.parse(schedule.textContent!)} />
  : records ? <StaffRecords config={JSON.parse(records.textContent!)} />
  : materials ? <StaffMaterials config={JSON.parse(materials.textContent!)} />
  : publishing ? <StaffNotices config={JSON.parse(publishing.textContent!)} />
  : catalog ? <StaffCatalog config={JSON.parse(catalog.textContent!)} />
  : calendar ? <Calendar period={JSON.parse(calendar.textContent!)} /> : app);
