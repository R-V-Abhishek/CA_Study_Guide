import { useQuery } from "@tanstack/react-query";
import { meQuery } from "../../api/client";
import { formatDay } from "../../lib/format";
import { EmptyState, Page } from "../../ui";

/** Stub until F2 replaces it. */
export default function TodayPage() {
  const me = useQuery(meQuery);
  return (
    <Page title="Today" margin={me.data ? formatDay(me.data.today) : undefined}>
      <EmptyState title="Not built yet">
        The day ledger arrives in stage F2: what was planned and what you studied.
      </EmptyState>
    </Page>
  );
}
