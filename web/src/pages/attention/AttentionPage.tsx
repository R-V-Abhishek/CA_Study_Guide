import { Link, Route, Routes } from "react-router";
import { EmptyState, Page } from "../../ui";
import { AttentionHome } from "./AttentionHome";
import { SourcesPage } from "./SourcesPage";

/** `/attention/*`: what needs a look, and the ingest status behind it. */
export default function AttentionPage() {
  return (
    <Routes>
      <Route index element={<AttentionHome />} />
      <Route path="sources" element={<SourcesPage />} />
      <Route
        path="*"
        element={
          <Page title="Not found">
            <EmptyState title="There is nothing at this address">
              <Link to="/attention">Back to Attention</Link>
            </EmptyState>
          </Page>
        }
      />
    </Routes>
  );
}
