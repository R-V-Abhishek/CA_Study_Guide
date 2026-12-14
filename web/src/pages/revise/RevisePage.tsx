import { Link, Route, Routes } from "react-router";
import "../../styles/revise.css";
import { EmptyState, Page } from "../../ui";
import { ReviseHome } from "./ReviseHome";
import { SheetPage } from "./SheetPage";

function NotFound() {
  return (
    <Page title="Not found in Revise">
      <EmptyState title="There is nothing at this address">
        <Link to="/revise">Back to Revise</Link>
      </EmptyState>
    </Page>
  );
}

/** `/revise/*`: the papers and their sheets, and one sheet beside its source pages. */
export default function RevisePage() {
  return (
    <Routes>
      <Route index element={<ReviseHome />} />
      <Route path=":sheetId" element={<SheetPage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
