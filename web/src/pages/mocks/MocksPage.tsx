import { Route, Routes } from "react-router";
import NotFoundPage from "../not-found/NotFoundPage";
import MockRun from "./MockRun";
import MocksHome from "./MocksHome";

/** `/mocks/*`: start and history, and one mock (running or finished) at `/mocks/:id`. */
export default function MocksPage() {
  return (
    <Routes>
      <Route index element={<MocksHome />} />
      <Route path=":id" element={<MockRun />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
