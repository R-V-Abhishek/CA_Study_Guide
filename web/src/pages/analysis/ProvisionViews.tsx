import type { Schemas } from "../../api/client";
import { displayTitle, formatNumber } from "../../lib/format";
import { conceptHref } from "../../lib/links";
import { Table, TextLink } from "../../ui";
import { attemptLabel, marksText, percentText } from "./analysisLogic";

type ProvisionAnalysis = Schemas["ProvisionAnalysis"];
type OverlapAnalysis = Schemas["OverlapAnalysis"];

/** Analysis 5: the provisions, and the units and topics, examined most. */
export function Provisions({ data }: { data: ProvisionAnalysis }) {
  return (
    <>
      <h3 className="analysis-sub">Provisions cited</h3>
      <Table
        caption={`Paper ${data.paper}: provisions by marks and attempts`}
        columns={[
          { key: "label", header: "Provision" },
          { key: "marks", header: "Marks", align: "end" },
          { key: "attempts", header: "Attempts", align: "end" },
          { key: "items", header: "Questions", align: "end" },
          { key: "last", header: "Last asked" },
        ]}
        rows={data.provisions.map((p) => ({
          key: p.key,
          cells: {
            label: p.label,
            marks: marksText(p.marks),
            attempts: `${p.attempts} of ${data.n}`,
            items: formatNumber(p.items),
            last: attemptLabel(p.last_asked),
          },
        }))}
        empty="No provisions cited in this paper's questions."
      />
      <h3 className="analysis-sub">Units and topics</h3>
      <Table
        caption={`Paper ${data.paper}: units and topics by marks and attempts`}
        columns={[
          { key: "topic", header: "Unit or topic" },
          { key: "marks", header: "Marks", align: "end" },
          { key: "attempts", header: "Attempts", align: "end" },
          { key: "items", header: "Questions", align: "end" },
        ]}
        rows={data.topics.map((t) => ({
          key: t.concept.id,
          cells: {
            topic: (
              <>
                <TextLink to={conceptHref(t.concept.id)}>{displayTitle(t.concept.title)}</TextLink>{" "}
                <span className="text-secondary">{t.concept.path}</span>
              </>
            ),
            marks: marksText(t.marks),
            attempts: `${t.attempts} of ${data.n}`,
            items: formatNumber(t.items),
          },
        }))}
        empty="No units or topics attributed."
      />
    </>
  );
}

const SOURCE_NAME = { rtp: "RTP", mtp: "MTP" } as const;

/** Analysis 9: how much of an attempt's RTP or MTP coverage the exam then examined, by chapter. */
export function Overlap({ data }: { data: OverlapAnalysis }) {
  return (
    <>
      <p className="text-secondary">
        Chapter level only. For each attempt, of the chapters its RTP or MTP series covered, the
        share the exam then examined, set against how often a covered chapter is examined in any
        attempt (the base rate). Question-level matches are too rare to count.
      </p>
      <Table
        caption={`Paper ${data.paper}: RTP and MTP coverage against the exam, by attempt`}
        columns={[
          { key: "attempt", header: "Attempt" },
          { key: "source", header: "Series" },
          { key: "covered", header: "Chapters covered", align: "end" },
          { key: "examined", header: "Then examined", align: "end" },
          { key: "share", header: "Share", align: "end" },
          { key: "base", header: "Base rate", align: "end" },
        ]}
        rows={data.rows.map((r) => ({
          key: `${r.attempt}-${r.source}`,
          cells: {
            attempt: attemptLabel(r.attempt),
            source: SOURCE_NAME[r.source],
            covered: formatNumber(r.covered),
            examined: formatNumber(r.examined),
            share: r.share === null ? "" : percentText(r.share),
            base: percentText(r.base_rate),
          },
        }))}
        empty="No RTP or MTP series held for this paper."
      />
      <h3 className="analysis-sub">By chapter</h3>
      <Table
        caption={`Paper ${data.paper}: RTP and MTP coverage by chapter`}
        columns={[
          { key: "chapter", header: "Chapter" },
          { key: "base", header: "Base rate", align: "end" },
          { key: "rtp", header: "RTP covered, then examined", align: "end" },
          { key: "mtp", header: "MTP covered, then examined", align: "end" },
        ]}
        rows={data.chapters.map((c) => ({
          key: c.chapter.id,
          cells: {
            chapter: (
              <TextLink to={conceptHref(c.chapter.id)}>{displayTitle(c.chapter.title)}</TextLink>
            ),
            base: percentText(c.base_rate),
            rtp: `${c.rtp_examined} of ${c.rtp_covered}`,
            mtp: `${c.mtp_examined} of ${c.mtp_covered}`,
          },
        }))}
        empty="No chapters analysed."
      />
    </>
  );
}
