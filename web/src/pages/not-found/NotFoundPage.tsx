import { Link } from "react-router";
import { EmptyState, Page } from "../../ui";

export default function NotFoundPage() {
  return (
    <Page title="Page not found">
      <EmptyState
        title="There is nothing at this address"
        action={<Link to="/">Back to Today</Link>}
      >
        Check the address, or go back to Today.
      </EmptyState>
    </Page>
  );
}
