import { formatNumber } from "../../lib/format";
import { analysisHref } from "../../lib/links";
import { TextLink } from "../../ui";
import { useChapters } from "../analysis/queries";

/** How often past exams asked a chapter, linked to the paper's patterns. Quiet without analysis. */
export function ExamRecord({ paper, chapter }: { paper: number; chapter: number }) {
  const analysis = useChapters(paper);
  const stats = analysis.data?.chapters.find((c) => c.chapter.id === chapter);
  if (!stats) return null;
  return (
    <span className="exam-record">
      <TextLink to={analysisHref(paper)}>
        {stats.asked === 0
          ? `Not asked in the last ${stats.n} exams`
          : `Asked in ${stats.asked} of ${stats.n} exams, ${formatNumber(stats.mean_marks, 0)} marks on average`}
      </TextLink>
    </span>
  );
}
