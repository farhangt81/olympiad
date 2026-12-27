import { useState, type FormEvent } from "react";

type Report = { created: number; updated: number; unchanged: number };
type Issue = { row: number; message: string };

export default function ProfileImport({url, csrf, close}: {url: string; csrf: string; close: () => void}) {
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [issues, setIssues] = useState<Issue[]>([]);
  function clearReport() { setError(""); setIssues([]); setReport(null); }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const body = new FormData(form);
    clearReport(); setBusy(true);
    try {
      const response = await fetch(url, {method: "POST", headers: {"X-CSRFToken": csrf}, body});
      if (response.ok) {
        setReport(await response.json());
        form.reset();
      } else {
        const problem = await response.json().catch(() => ({}));
        setError(response.status === 403 ? "نشست یا دسترسی شما تغییر کرده است." : problem.detail || "ورود فایل انجام نشد.");
        setIssues(problem.errors || []);
      }
    } catch { setError("نتیجه دریافت نشد. پس از برقراری ارتباط می‌توانید همین فایل را دوباره ارسال کنید."); }
    finally { setBusy(false); }
  }
  return <form className="staff-card" onSubmit={submit}>
    <h2>ورود پرونده‌ها از اکسل</h2>
    <p>سامانه برای دانش‌پژوهانی که با کد ملی خود حساب ندارند، به‌طور خودکار حساب می‌سازد. رمز عبور حساب‌های موجود تغییر نمی‌کند.</p>
    <p>کلاس با نام دوره و سال پیدا می‌شود.
      برای عضویت عمومی، المپیاد را خالی بگذارید.</p>
    <p>سلول‌های اختیاری خالی اطلاعات قبلی را حفظ می‌کنند. اگر ردیفی خطا داشته باشد، کل فایل ثبت نمی‌شود.</p>
    <a href={url} download>دریافت الگوی اکسل</a>
    <label htmlFor="profile-workbook">فایل اکسل (.xlsx)</label>
    <input id="profile-workbook" name="file" type="file" accept=".xlsx" required disabled={busy} onChange={clearReport}/>
    {error && <div role="alert" className="error">{error}
      {issues.length > 0 && <ul>{issues.map(issue => <li key={issue.row}>ردیف {issue.row} — {issue.message}</li>)}</ul>}
    </div>}
    {report && <p role="status">ایجاد: {report.created}، ویرایش: {report.updated}، بدون تغییر: {report.unchanged}</p>}
    <div className="staff-actions"><button disabled={busy}>{busy ? "در حال پردازش…" : "ثبت فایل"}</button>
      <button type="button" className="secondary" disabled={busy} onClick={close}>بازگشت به پرونده‌ها</button></div>
  </form>;
}
