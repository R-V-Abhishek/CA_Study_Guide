import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { Button, ProblemMessage, TextField } from "../../ui";

export type ConceptRef = Schemas["ConceptRef"];

export type ConceptPickerProps = {
  /** Field label, e.g. "Tag with a concept". */
  label: string;
  /** Limit results to one paper. */
  paper?: number | undefined;
  onPick: (concept: ConceptRef) => void;
  /** Disables the result buttons while a pick is being saved. */
  busy?: boolean;
};

/**
 * Search concepts by title or citation key (`/search`) and pick one, for attention tagging
 * (F1/F2 contract 4). Owned by F1 lane A.
 */
export function ConceptPicker({ label, paper, onPick, busy = false }: ConceptPickerProps) {
  const [query, setQuery] = useState("");
  const q = useDeferredValue(query.trim());
  const results = useQuery({
    queryKey: keys.search(q, paper),
    queryFn: () =>
      unwrap(api.GET("/api/search", { params: { query: { q, paper: paper ?? null, limit: 10 } } })),
    enabled: q.length >= 2,
  });
  return (
    <div>
      <TextField label={label} name="concept-search" value={query} onChange={setQuery} />
      {q.length >= 2 && results.isPending && <p className="picker-note">Searching...</p>}
      {results.isError && <ProblemMessage error={results.error} />}
      {results.data && results.data.concepts.length === 0 && (
        <p className="picker-note" role="status">
          No concepts match "{q}".
        </p>
      )}
      {results.data && results.data.concepts.length > 0 && (
        <ul className="picker-results" aria-label="Matching concepts">
          {results.data.concepts.map((concept) => (
            <li key={concept.id}>
              <Button variant="quiet" size="sm" disabled={busy} onClick={() => onPick(concept)}>
                <span className="picker-path">{concept.path}</span> {concept.title}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
