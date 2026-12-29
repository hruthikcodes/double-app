import clsx from "clsx";
import { useEffect, useRef, useState } from "react";

import { inputClasses } from "./Field";

const WAIT_MS = 300;

/** Searches once someone stops typing for a moment, not with every letter. */
export function SearchField({
  label,
  placeholder,
  value,
  onChange,
}: {
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [text, setText] = useState(value);
  const passedOn = useRef(value);
  const timer = useRef<number>(undefined);
  const search = useRef(onChange); // the filters may have changed by the time we search
  useEffect(() => {
    search.current = onChange;
  });

  // Changed by something else: a link, or going back.
  useEffect(() => {
    if (value === passedOn.current) return;
    passedOn.current = value;
    setText(value);
  }, [value]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  return (
    <input
      type="search"
      className={clsx(inputClasses, "max-w-xs")}
      aria-label={label}
      placeholder={placeholder}
      maxLength={100}
      value={text}
      onChange={(e) => {
        const next = e.target.value;
        setText(next);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => {
          passedOn.current = next.trim();
          search.current(next.trim());
        }, WAIT_MS);
      }}
    />
  );
}
