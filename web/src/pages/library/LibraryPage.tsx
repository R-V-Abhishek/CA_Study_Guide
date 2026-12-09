import { Link, Route, Routes } from "react-router";
import { EmptyState, Page } from "../../ui";
import { ConceptPage } from "./ConceptPage";
import { DocumentPage } from "./DocumentPage";
import { DocumentsPage } from "./DocumentsPage";
import { LibraryHome } from "./LibraryHome";
import { ReaderPage } from "./ReaderPage";
import { SearchPage } from "./SearchPage";
import { SourcePageRoute } from "./SourcePageRoute";

function NotFound() {
  return (
    <Page title="Not found in the library">
      <EmptyState title="There is nothing at this address">
        <Link to="/library">Back to the Library</Link>
      </EmptyState>
    </Page>
  );
}

/** `/library/*`: papers and concept trees, documents, the reader, source pages and search. */
export default function LibraryPage() {
  return (
    <Routes>
      <Route index element={<LibraryHome />} />
      <Route path="search" element={<SearchPage />} />
      <Route path="concepts/:id" element={<ConceptPage />} />
      <Route path="documents" element={<DocumentsPage />} />
      <Route path="documents/:id" element={<DocumentPage />} />
      <Route path="documents/:id/pages/:page" element={<SourcePageRoute />} />
      <Route path="items/:id" element={<ReaderPage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
