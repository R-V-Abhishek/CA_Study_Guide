import { Navigate, Route, Routes } from "react-router";
import CalendarView from "./CalendarView";
import DayView from "./DayView";
import DraftView from "./DraftView";
import TopicsView from "./TopicsView";

export default function PlanPage() {
  return (
    <Routes>
      <Route index element={<Navigate to="calendar" replace />} />
      <Route path="calendar" element={<CalendarView />} />
      <Route path="topics" element={<TopicsView />} />
      <Route path="draft" element={<DraftView />} />
      <Route path="days/:date" element={<DayView />} />
      <Route path="*" element={<Navigate to="/plan/calendar" replace />} />
    </Routes>
  );
}
