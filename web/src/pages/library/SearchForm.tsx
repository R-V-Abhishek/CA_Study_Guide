import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Button, TextField } from "../../ui";

/** The library search field; submitting goes to `/library/search?q=`. */
export function SearchForm({ initial = "" }: { initial?: string }) {
  const [q, setQ] = useState(initial);
  const navigate = useNavigate();
  const form = useRef<HTMLFormElement>(null);
  // An empty search page is opened to type in it.
  useEffect(() => {
    if (initial === "") form.current?.querySelector("input")?.focus();
  }, [initial]);
  return (
    <form
      ref={form}
      role="search"
      aria-label="Library search"
      className="search-form"
      onSubmit={(event) => {
        event.preventDefault();
        const text = q.trim();
        if (text) void navigate(`/library/search?q=${encodeURIComponent(text)}`);
      }}
    >
      <TextField
        label="Search the library"
        name="q"
        value={q}
        onChange={setQ}
        hint="A word, or a section such as 194J or Ind AS 115."
      />
      <Button type="submit" variant="primary">
        Search
      </Button>
    </form>
  );
}
