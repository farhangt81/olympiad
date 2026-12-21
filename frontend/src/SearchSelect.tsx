import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { asciiDigits } from "./digits";
import type { Page } from "./staffApi";
import "./search-select.css";

type Choice = { id: string | number; name: string; semester?: number };
type Props = {
  id: string;
  name?: string;
  options?: Choice[];
  remote?: string;
  exclude?: number;
  initialLabel?: string;
  value?: string | number | null;
  defaultValue?: string | number | null;
  onChange?: (id: string) => void;
  empty?: string;
  disabled?: boolean;
  required?: boolean;
};

function label(item: Choice) {
  return item.semester == null ? item.name : item.name + " · " + item.semester;
}

function searchable(text: string) {
  return asciiDigits(text).toLowerCase().replace(/ي/g, "ی").replace(/ك/g, "ک").trim();
}

// Only teachers and related courses use paginated, permission-scoped endpoints.
function useRemoteOptions(remote: string | undefined, query: string, page: number, retry: number) {
  const [results, setResults] = useState<Choice[]>([]);
  const [more, setMore] = useState(false);
  const [status, setStatus] = useState<"loading" | "error" | "ready">("ready");
  useEffect(() => {
    if (!remote) return;
    if (page === 1) setResults([]);
    setStatus("loading");
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      const url = new URL(remote, location.origin);
      url.searchParams.set("search", query);
      url.searchParams.set("page", String(page));
      try {
        const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error();
        const data: Page<Choice> = await response.json();
        if (controller.signal.aborted) return;
        setResults(previous => page === 1 ? data.results : [...previous, ...data.results]);
        setMore(Boolean(data.next));
        setStatus("ready");
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      }
    }, query && page === 1 ? 200 : 0);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [remote, query, page, retry]);
  return { results, more, status };
}

export default function SearchSelect({id, name, options = [], remote, exclude, initialLabel,
  value, defaultValue, onChange, empty = "انتخاب کنید", required, disabled}: Props) {
  const [selection, setSelection] = useState(String(defaultValue ?? ""));
  const selected = value === undefined ? selection : String(value ?? "");
  const [chosenLabel, setChosenLabel] = useState(initialLabel);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(-1);
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const api = useRemoteOptions(open ? remote : undefined, query, page, retry);
  const items = remote ? api.results.filter(item => item.id !== exclude) : options;
  const current = items.find(item => String(item.id) === selected);
  const display = selected ? (current ? label(current) : chosenLabel ?? "") : "";
  const filter = searchable(query);
  const matches = remote ? items : items.filter(item => searchable(label(item)).includes(filter));
  const rows: Choice[] = !required && !filter ? [{id: "", name: empty}, ...matches] : matches;
  const action = remote && api.status === "error" ? "تلاش مجدد" :
    remote && api.status === "ready" && api.more ? "نمایش بیشتر" : "";
  const count = rows.length + (action ? 1 : 0);
  const loading = remote && api.status === "loading";
  const listId = id + "-options";

  useLayoutEffect(() => {
    if (!open) return;
    const field = input.current!;
    const menu = list.current!;
    const viewport = window.visualViewport;
    function positionMenu() {
      const rect = field.getBoundingClientRect();
      const top = viewport?.offsetTop ?? 0;
      const above = rect.top - top;
      const below = (viewport?.height ?? window.innerHeight) + top - rect.bottom;
      menu.classList.toggle("above", below < 240 && above > below);
      menu.style.maxHeight = Math.max(100, Math.min(272, Math.max(above, below) - 16)) + "px";
    }
    positionMenu();
    window.addEventListener("scroll", positionMenu);
    window.addEventListener("resize", positionMenu);
    viewport?.addEventListener("resize", positionMenu);
    viewport?.addEventListener("scroll", positionMenu);
    return () => {
      window.removeEventListener("scroll", positionMenu);
      window.removeEventListener("resize", positionMenu);
      viewport?.removeEventListener("resize", positionMenu);
      viewport?.removeEventListener("scroll", positionMenu);
    };
  }, [open]);

  useEffect(() => {
    if (open && active >= 0) list.current?.children[active]?.scrollIntoView({block: "nearest"});
    if (!open && input.current === document.activeElement) input.current?.select();
  }, [active, open]);

  function close() {
    setOpen(false);
    setActive(-1);
    setQuery("");
    setPage(1);
  }
  function choose(index: number) {
    if (index === rows.length && action) {
      if (api.status === "error") setRetry(n => n + 1);
      else setPage(n => n + 1);
      return;
    }
    const item = rows[index];
    if (!item) return;
    const next = String(item.id);
    setSelection(next);
    setChosenLabel(label(item));
    close();
    if (next !== selected) onChange?.(next);
  }
  function keyboard(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Escape" && open) {
      event.preventDefault();
      close();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setActive(event.key === "ArrowDown" ? Math.min(active + 1, count - 1) :
        active < 0 ? count - 1 : Math.max(active - 1, 0));
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      if (active >= 0) choose(active);
      else if (!filter) close();
      else if (rows.length) choose(0);
    }
  }

  return <div className="choice-picker">
    {name && <input type="hidden" name={name} value={selected} disabled={disabled} />}
    <input id={id} ref={input} role="combobox" autoComplete="off" aria-autocomplete="list"
      aria-expanded={open} aria-controls={open ? listId : undefined}
      aria-activedescendant={open && active >= 0 && active < count ? listId + "-" + active : undefined}
      required={required} disabled={disabled} value={open ? query : display}
      placeholder={open ? "جستجو…" : empty} onFocus={() => setOpen(true)}
      onClick={() => setOpen(true)} onBlur={close} onKeyDown={keyboard}
      onChange={event => {
        setOpen(true); setQuery(event.target.value); setPage(1); setActive(-1);
      }} />
    {open && <div className="choice-menu" ref={list} id={listId} role="listbox"
      aria-label={input.current?.labels?.[0]?.textContent ?? undefined}
      onMouseDown={event => event.preventDefault()}>
      {rows.map((item, index) =>
        <div role="option" key={item.id} id={listId + "-" + index}
          aria-selected={String(item.id) === selected} data-active={index === active}
          onClick={() => choose(index)}>{label(item)}</div>)}
      {action && <div role="option" aria-selected={false} id={listId + "-" + rows.length}
        data-active={active === rows.length} className="choice-action" onClick={() => choose(rows.length)}>{action}</div>}
      {loading && <div role="status">در حال دریافت…</div>}
      {!loading && !count && <div role="status">موردی پیدا نشد.</div>}
    </div>}
  </div>;
}
