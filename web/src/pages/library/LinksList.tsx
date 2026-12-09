import { Link } from "react-router";
import type { Schemas } from "../../api/client";
import { conceptHref, documentHref, itemHref } from "../../lib/links";
import { LINK_LABELS } from "./labels";

type LinkOut = Schemas["LinkOut"];

/** Corrigenda and statutory or judicial updates that point at an item, concept or document. */
export function LinksList({ links }: { links: readonly LinkOut[] }) {
  return (
    <ul className="link-list" aria-label="Corrigenda and updates">
      {links.map((link, i) => (
        <li key={i}>
          <span className="link-kind">{LINK_LABELS[link.kind]}</span>
          <Link to={documentHref(link.document_id)}>{link.document_title}</Link>
          {link.item_id !== null && (
            <>
              {", "}
              <Link to={itemHref(link.item_id)}>item {link.item_id}</Link>
            </>
          )}
          {" on "}
          <Link to={conceptHref(link.concept.id)}>{link.concept.title}</Link>
          {link.note && <span className="item-row-concept">. {link.note}</span>}
        </li>
      ))}
    </ul>
  );
}
