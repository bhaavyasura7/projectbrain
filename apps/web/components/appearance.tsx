import { useEffect, useState, useRef, useId } from "react";
import { Monitor, Sun, Moon, Check, ChevronDown } from "./icons";
import {
  preference,
  resolveTheme,
  themeKey,
  type Theme,
} from "../services/theme";
const choices = [
  { value: "system", label: "System", Icon: Monitor },
  { value: "light", label: "Light", Icon: Sun },
  { value: "dark", label: "Dark", Icon: Moon },
] as const;

export function Appearance() {
  const [mode, setMode] = useState<Theme | null>(null);
  useEffect(() => {
    const read = () => {
      try {
        setMode(preference(localStorage.getItem(themeKey)));
      } catch {
        setMode("system");
      }
    };
    const storage = (event: StorageEvent) => {
      if (event.key === themeKey || event.key === null) read();
    };
    read();
    window.addEventListener("storage", storage);
    return () => window.removeEventListener("storage", storage);
  }, []);
  useEffect(() => {
    if (!mode) return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const sync = () => {
      document.documentElement.dataset.theme = resolveTheme(
        mode,
        media.matches,
      );
    };
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, [mode]);
  const selected = choices.findIndex((c) => c.value === (mode ?? "system"));
  const { Icon, label } = choices[selected];
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const options = useRef<(HTMLButtonElement | null)[]>([]);
  const [cursor, move] = useState<number | null>(null);
  const open = cursor !== null;
  useEffect(() => {
    if (cursor !== null)
      options.current[cursor]?.focus({ preventScroll: true });
  }, [cursor]);
  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) move(null);
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);
  function close() {
    move(null);
    trigger.current?.focus({ preventScroll: true });
  }
  function choose(next: Theme) {
    setMode(next);
    try {
      localStorage.setItem(themeKey, next);
    } catch {
      /* Keep the session preference when storage is blocked. */
    }
    close();
  }
  return (
    <div
      ref={root}
      className="appearance"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) move(null);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.preventDefault();
          close();
          return;
        }
        if (e.altKey || e.ctrlKey || e.metaKey) return;
        const count = choices.length;
        let next: number;
        switch (e.key) {
          case "ArrowDown":
          case "ArrowRight":
            next = cursor === null ? selected : (cursor + 1) % count;
            break;
          case "ArrowUp":
          case "ArrowLeft":
            next = cursor === null ? selected : (cursor + count - 1) % count;
            break;
          case "Home":
            if (!open) return;
            next = 0;
            break;
          case "End":
            if (!open) return;
            next = count - 1;
            break;
          default:
            return;
        }
        e.preventDefault();
        move(next);
      }}
    >
      <button
        ref={trigger}
        tabIndex={open ? -1 : 0}
        onMouseDown={(event) => {
          if (open) event.preventDefault();
        }}
        type="button"
        className="glass appearance-trigger"
        aria-label={"Appearance, " + label}
        title={"Appearance · " + label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => move(open ? null : selected)}
      >
        <Icon size={18} />
        <ChevronDown size={12} />
      </button>
      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label="Appearance"
          aria-orientation="horizontal"
          className="appearance-panel"
        >
          <div aria-hidden="true" className="appearance-caption">
            Appearance
          </div>
          <div role="presentation" className="appearance-choices">
            {choices.map(({ value, label }, i) => (
              <button
                key={value}
                type="button"
                ref={(el) => {
                  options.current[i] = el;
                }}
                role="menuitemradio"
                onMouseDown={(event) => event.preventDefault()}
                aria-checked={selected === i}
                tabIndex={-1}
                onClick={() => choose(value)}
              >
                <span
                  aria-hidden="true"
                  className={"appearance-sample sample-" + value}
                >
                  <span />
                  <span />
                </span>
                <span className="appearance-label">
                  {label}
                  {selected === i && <Check size={13} />}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
