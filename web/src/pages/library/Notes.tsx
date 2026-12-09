import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { formatDateTime } from "../../lib/format";
import { Button, ConfirmDialog, EmptyState, ProblemMessage, Skeleton, useToast } from "../../ui";
import { TextAreaField } from "./TextAreaField";

type Note = Schemas["NoteOut"];
type Target = { item: number } | { concept: number };

function NoteEntry({ note }: { note: Note }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(note.body);
  const [confirming, setConfirming] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      unwrap(
        api.PATCH("/api/notes/{note_id}", {
          params: { path: { note_id: note.id } },
          body: { body },
        }),
      ),
    onSuccess: async () => {
      setEditing(false);
      await invalidate(STALE_AFTER.content);
      toast.show({ message: "Note saved" });
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/api/notes/{note_id}", { params: { path: { note_id: note.id } } })),
    onSuccess: async () => {
      setConfirming(false);
      await invalidate(STALE_AFTER.content);
      toast.show({ message: "Note deleted" });
    },
  });
  return (
    <li className="note">
      {editing ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <TextAreaField label="Edit note" name="body" value={body} onChange={setBody} />
          {save.error && <ProblemMessage error={save.error} />}
          <div className="row-actions">
            <Button type="submit" variant="primary" size="sm" busy={save.isPending}>
              Save note
            </Button>
            <Button
              size="sm"
              variant="quiet"
              onClick={() => {
                setEditing(false);
                setBody(note.body);
              }}
            >
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <>
          <p>{note.body}</p>
          <span className="note-meta">{formatDateTime(note.updated_at)}</span>
          <div className="row-actions">
            <Button size="sm" variant="quiet" onClick={() => setEditing(true)}>
              Edit
            </Button>
            <Button size="sm" variant="quiet" onClick={() => setConfirming(true)}>
              Delete
            </Button>
          </div>
        </>
      )}
      <ConfirmDialog
        open={confirming}
        title="Delete this note?"
        confirmLabel="Delete note"
        busy={remove.isPending}
        error={remove.error}
        onConfirm={() => remove.mutate()}
        onCancel={() => setConfirming(false)}
      >
        <p>{note.body}</p>
      </ConfirmDialog>
    </li>
  );
}

/** Your notes on an item or a concept: list, add, edit, delete. Place it inside a Panel. */
export function Notes({ target }: { target: Target }) {
  const toast = useToast();
  const [body, setBody] = useState("");
  const filters = "item" in target ? { item: target.item } : { concept: target.concept };
  const list = useCursorList(keys.notes(filters), (cursor) =>
    unwrap(
      api.GET("/api/notes", {
        params: {
          query: {
            item: "item" in target ? target.item : null,
            concept: "concept" in target ? target.concept : null,
            cursor: cursor ?? null,
          },
        },
      }),
    ),
  );
  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/notes", {
          body: {
            body: body.trim(),
            item_id: "item" in target ? target.item : null,
            concept_id: "concept" in target ? target.concept : null,
          },
        }),
      ),
    onSuccess: async () => {
      setBody("");
      await invalidate(STALE_AFTER.content);
      toast.show({ message: "Note added" });
    },
  });
  return (
    <>
      {list.isPending && <Skeleton label="Loading notes" />}
      {list.error !== null && <ProblemMessage error={list.error} onRetry={list.refetch} />}
      {!list.isPending && list.items.length === 0 && (
        <EmptyState title="No notes yet">Write one below.</EmptyState>
      )}
      {list.items.length > 0 && (
        <ul className="link-list" aria-label="Notes">
          {list.items.map((note) => (
            <NoteEntry key={note.id} note={note} />
          ))}
        </ul>
      )}
      {list.hasMore && (
        <Button busy={list.isFetchingMore} onClick={list.loadMore}>
          Show more notes
        </Button>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (body.trim()) create.mutate();
        }}
      >
        <TextAreaField label="New note" name="note" value={body} onChange={setBody} />
        {create.error && <ProblemMessage error={create.error} />}
        <div className="row-actions">
          <Button type="submit" busy={create.isPending} disabled={!body.trim()}>
            Add note
          </Button>
        </div>
      </form>
    </>
  );
}
