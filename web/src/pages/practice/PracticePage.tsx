import { Route, Routes } from "react-router";
import NotFoundPage from "../not-found/NotFoundPage";
import PracticeChooser from "./PracticeChooser";
import PracticeHome from "./PracticeHome";
import PracticeSession from "./PracticeSession";

/** `/practice/*`: today's questions and timed papers, the chooser, and a session on a concept or a document. */
export default function PracticePage() {
  return (
    <Routes>
      <Route index element={<PracticeHome />} />
      <Route path="choose" element={<PracticeChooser />} />
      <Route path="session" element={<PracticeSession />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
