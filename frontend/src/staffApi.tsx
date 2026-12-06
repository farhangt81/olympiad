import { useEffect, useState } from "react";

export type Page<T> = { count: number; results: T[]; next: string | null; previous: string | null };
export type Errors = Record<string, string | string[]>;
const numbers = new Intl.NumberFormat("fa-IR", { useGrouping: false });

export async function readError(response: Response): Promise<Errors> {
  if (response.status === 403) return { detail: "دسترسی یا نشست شما تغییر کرده است. صفحه را دوباره باز کنید." };
  const error = await response.json().catch(() => null);
  return error && typeof error === "object" ? error : { detail: "درخواست انجام نشد." };
}

export function useStaffData<T>(url: string | null, revision = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError("");
    if (url) {
      (async () => {
        const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error(Object.values(await readError(response)).flat().join(" "));
        const result = await response.json();
        if (!controller.signal.aborted) setData(result);
      })().catch(error => {
        if (!controller.signal.aborted) setError(error instanceof TypeError ? "ارتباط با سامانه برقرار نشد." : error.message);
      });
    }
    return () => controller.abort();
  }, [url, revision]);
  return { data, error };
}

export function Pager({ page, number, move }: { page: Pick<Page<unknown>, "next" | "previous">; number: number; move: (n: number) => void }) {
  if (!page.next && !page.previous) return null;
  return <div className="staff-actions">
    <button type="button" className="secondary" disabled={!page.previous} onClick={() => move(number - 1)}>قبل</button>
    <span>صفحهٔ {numbers.format(number)}</span>
    <button type="button" className="secondary" disabled={!page.next} onClick={() => move(number + 1)}>بعد</button>
  </div>;
}
