import { Route, Routes } from "react-router";
import NotFoundPage from "../not-found/NotFoundPage";
import PracticeHome from "./PracticeHome";
import PracticeSession from "./PracticeSession";

/** `/practice/*`: the chooser, and a session on a concept or a document. */
export default function PracticePage() {
  return (
    <Routes>
      <Route index element={<PracticeHome />} />
      <Route path="session" element={<PracticeSession />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
