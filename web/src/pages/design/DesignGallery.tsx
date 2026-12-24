/**
 * The /design gallery: every ui/ component in every state. Dev and test builds only (the
 * route is absent from production), so Temml is only ever bundled into those. All content is
 * invented: generic finance examples, made-up page references and document ids.
 */
import temml from "temml";
import { useId, useState, type ReactNode } from "react";
import { ApiProblem } from "../../api/client";
import { applyTheme, readTheme, type ThemeChoice } from "../../lib/theme";
import "../../styles/gallery.css";
import {
  Badge,
  Button,
  ButtonLink,
  CheckboxField,
  CheckboxGroup,
  ComparisonTable,
  Columns,
  ConfirmDialog,
  Dialog,
  EmptyState,
  Entries,
  ExamHook,
  ExamStrip,
  ExaminerSaid,
  Flow,
  Formula,
  Icon,
  IconButton,
  KeyIdea,
  KeyboardShortcut,
  MarginRow,
  MemoryAid,
  Page,
  Panel,
  Pitfall,
  Printed,
  ProblemMessage,
  ProgressFraction,
  SelectField,
  SheetBlock,
  SheetSection,
  Skeleton,
  SourceCite,
  SplitPane,
  StatList,
  Table,
  Tabs,
  TermGrid,
  TextField,
  Toast,
  ToastProvider,
  Tree,
  TreeRow,
  TextLink,
  useToast,
  WeightBar,
  WorkedExample,
  type IconName,
} from "../../ui";

const ICONS: readonly IconName[] = [
  "today",
  "plan",
  "library",
  "practice",
  "mocks",
  "analysis",
  "revise",
  "attention",
  "settings",
  "sign-out",
  "expand",
  "collapse",
  "close",
  "external",
];

const COMPOUND = temml.renderToString(String.raw`A = P\left(1+\frac{r}{n}\right)^{nt}`, {
  displayMode: true,
});
const NPV = temml.renderToString(String.raw`\mathrm{NPV} = \sum_{t=0}^{n} \frac{C_t}{(1+r)^{t}}`, {
  displayMode: true,
});
const RATE = temml.renderToString(
  String.raw`r_{\mathrm{eff}} = \left(1+\frac{r}{n}\right)^{n} - 1`,
);

function Section({ name, note, children }: { name: string; note?: string; children: ReactNode }) {
  const id = useId();
  return (
    <section className="gallery-section margin-grid" aria-labelledby={id}>
      <h2 id={id}>{name}</h2>
      {note !== undefined && <p className="gallery-note">{note}</p>}
      {children}
    </section>
  );
}

function Demo({
  label,
  stack = false,
  children,
}: {
  label: string;
  stack?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="demo">
      <p className="demo-label">{label}</p>
      <div className={stack ? "demo-stack" : "demo-body"}>{children}</div>
    </div>
  );
}

function noop() {}

function ThemeControl() {
  const [choice, setChoice] = useState<ThemeChoice>(readTheme);
  return (
    <div className="gallery-theme">
      <SelectField
        label="Theme"
        name="theme"
        value={choice}
        options={[
          { value: "system", label: "System" },
          { value: "light", label: "Light" },
          { value: "dark", label: "Dark" },
        ]}
        onChange={(value) => {
          const next = value as ThemeChoice;
          setChoice(next);
          applyTheme(next);
        }}
      />
    </div>
  );
}

function ButtonSection() {
  return (
    <Section name="Button" note="One primary action per view; secondary outlines; quiet is text.">
      <Demo label="Primary, secondary and quiet">
        <Button variant="primary">Mark as studied</Button>
        <Button variant="secondary">Start mock</Button>
        <Button variant="quiet">Skip today</Button>
      </Demo>
      <Demo label="Small">
        <Button variant="primary" size="sm">
          Save
        </Button>
        <Button size="sm">Edit</Button>
        <Button variant="quiet" size="sm">
          Reset
        </Button>
      </Demo>
      <Demo label="Busy and disabled">
        <Button variant="primary" busy>
          Saving
        </Button>
        <Button disabled>Unavailable</Button>
      </Demo>
    </Section>
  );
}

function FieldsSection() {
  const [name, setName] = useState("Asha");
  const [hours, setHours] = useState("0");
  const [paper, setPaper] = useState("p1");
  const [agree, setAgree] = useState(true);
  const [days, setDays] = useState<string[]>(["mon", "wed"]);
  const dayOptions = [
    { value: "mon", label: "Mon" },
    { value: "tue", label: "Tue" },
    { value: "wed", label: "Wed" },
    { value: "thu", label: "Thu" },
    { value: "fri", label: "Fri" },
  ];
  return (
    <>
      <Section name="TextField">
        <div className="demo-fields">
          <TextField label="Display name" name="name" value={name} onChange={setName} />
          <TextField
            label="Hours per week"
            name="hours"
            type="number"
            value="20"
            onChange={noop}
            hint="Used to size the plan."
          />
          <TextField
            label="Hours on weekdays"
            name="hours_weekday"
            type="number"
            value={hours}
            onChange={setHours}
            error="Enter at least 1 hour."
          />
          <TextField label="Exam date" name="exam" value="2027-05-02" onChange={noop} disabled />
        </div>
      </Section>
      <Section name="SelectField">
        <div className="demo-fields">
          <SelectField
            label="Paper"
            name="paper"
            value={paper}
            onChange={setPaper}
            options={[
              { value: "p1", label: "Paper 1" },
              { value: "p2", label: "Paper 2" },
            ]}
            hint="Shown first on Today."
          />
          <SelectField
            label="Attempt"
            name="attempt"
            value="may"
            onChange={noop}
            options={[{ value: "may", label: "May 2027" }]}
            error="Pick an attempt."
          />
          <SelectField
            label="Region"
            name="region"
            value="in"
            onChange={noop}
            options={[{ value: "in", label: "India" }]}
            disabled
          />
        </div>
      </Section>
      <Section name="CheckboxField">
        <div className="demo-fields">
          <CheckboxField
            label="Remind me each morning"
            name="remind"
            checked={agree}
            onChange={setAgree}
            hint="Shown on Today only."
          />
          <CheckboxField label="Include mock tests" name="mocks" checked={false} onChange={noop} />
          <CheckboxField
            label="Share progress"
            name="share"
            checked={false}
            onChange={noop}
            error="This choice is required."
          />
          <CheckboxField label="Locked option" name="locked" checked disabled onChange={noop} />
        </div>
      </Section>
      <Section name="CheckboxGroup">
        <div className="demo-fields">
          <CheckboxGroup
            label="Study days"
            name="days"
            values={days}
            options={dayOptions}
            onChange={setDays}
            hint="Pick at least two."
          />
          <CheckboxGroup
            label="Rest days"
            name="rest"
            values={[]}
            options={dayOptions}
            onChange={noop}
            error="Choose a rest day."
          />
          <CheckboxGroup
            label="Locked days"
            name="locked_days"
            values={["tue"]}
            options={dayOptions}
            onChange={noop}
            disabled
          />
        </div>
      </Section>
    </>
  );
}

function DialogSection() {
  const [open, setOpen] = useState(false);
  return (
    <Section
      name="Dialog"
      note="Native dialog: focus stays inside; Escape closes and returns focus."
    >
      <Demo label="A dialog with actions">
        <Button onClick={() => setOpen(true)}>Open dialog</Button>
      </Demo>
      <Dialog
        open={open}
        title="Rename plan"
        onClose={() => setOpen(false)}
        description="Plans are private to you."
        actions={
          <>
            <Button variant="quiet" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => setOpen(false)}>
              Save name
            </Button>
          </>
        }
      >
        <TextField label="Plan name" name="plan_name" value="Spring plan" onChange={noop} />
      </Dialog>
    </Section>
  );
}

function ConfirmDialogSection() {
  const [open, setOpen] = useState(false);
  const [failing, setFailing] = useState(false);
  return (
    <Section
      name="ConfirmDialog"
      note="States the action and previews what changes before the owner confirms."
    >
      <Demo label="Preview pattern, and a failed confirm">
        <Button onClick={() => setOpen(true)}>Unmark 3 topics</Button>
        <Button onClick={() => setFailing(true)}>Unmark with an error</Button>
      </Demo>
      <ConfirmDialog
        open={open}
        title="Unmark 3 topics?"
        confirmLabel="Unmark 3 topics"
        onConfirm={() => setOpen(false)}
        onCancel={() => setOpen(false)}
      >
        <p>These topics go back to not studied:</p>
        <ul>
          <li>4.1 Simple interest</li>
          <li>4.2 Compound interest</li>
          <li>4.3 Effective rate</li>
        </ul>
      </ConfirmDialog>
      <ConfirmDialog
        open={failing}
        title="Unmark 1 topic?"
        confirmLabel="Unmark 1 topic"
        onConfirm={noop}
        onCancel={() => setFailing(false)}
        error={
          new ApiProblem({
            status: 500,
            code: "server_error",
            title: "Server error",
            detail: "The change was not saved.",
          })
        }
      >
        <p>4.4 Present value goes back to not studied.</p>
      </ConfirmDialog>
    </Section>
  );
}

function TabsSection() {
  const [selected, setSelected] = useState("concepts");
  return (
    <Section name="Tabs" note="Arrow keys, Home and End move between tabs.">
      <Tabs
        label="Chapter views"
        selected={selected}
        onSelect={setSelected}
        tabs={[
          { id: "concepts", label: "Concepts", panel: <p>Twelve concepts in this chapter.</p> },
          { id: "questions", label: "Questions", panel: <p>Forty questions in this chapter.</p> },
          { id: "sheet", label: "Sheet", panel: <p>No sheet drafted yet.</p> },
        ]}
      />
    </Section>
  );
}

function TreeSections() {
  const [open, setOpen] = useState<Record<string, boolean>>({ ch4: true });
  const toggle = (key: string) => setOpen((all) => ({ ...all, [key]: !all[key] }));
  return (
    <>
      <Section name="Tree" note="A list of rows whose margin notes sit in the page margin.">
        <Tree
          label="Sample chapters"
          columns={{ progress: "Topics studied", aside: "Exam weight" }}
        >
          <TreeRow
            name="Chapter 1 Basics"
            margin="Pass 1"
            progress={<ProgressFraction done={3} total={8} unit="topics" />}
            aside="4%"
            actions={
              <TextLink to="/design" quiet>
                Practise
              </TextLink>
            }
          />
          <TreeRow
            name="Chapter 2 Ratios"
            margin="Pass 2"
            progress={<ProgressFraction done={5} total={5} unit="topics" />}
          />
        </Tree>
      </Section>
      <Section
        name="TreeRow"
        note="Leaf, collapsed and expanded rows with margin notes and nesting."
      >
        <Panel title="Chapters" margin="9 Dec" aside="Paper 1">
          <Tree label="Paper 1 chapters">
            <TreeRow
              name="Chapter 3 Leaf row"
              margin="Pass 1"
              progress={<ProgressFraction done={0} total={0} unit="topics" />}
              aside="2.5%"
            />
            <TreeRow
              name="Chapter 4 Interest and time value"
              expanded={Boolean(open.ch4)}
              onToggle={() => toggle("ch4")}
              margin="Pass 2"
              progress={<ProgressFraction done={7} total={12} unit="topics" />}
              aside="13.5%"
              badges={<Badge kind="outdated" />}
            >
              <TreeRow
                name="4.1 Simple interest"
                level={1}
                margin="12 Dec"
                progress={<ProgressFraction done={4} total={4} unit="questions" />}
                badges={<Badge kind="auto" />}
              />
              <TreeRow
                name="4.2 Compound interest"
                level={1}
                expanded={Boolean(open.ch42)}
                onToggle={() => toggle("ch42")}
                margin="Pass 3"
                progress={<ProgressFraction done={3} total={8} unit="questions" />}
              >
                <TreeRow
                  name="4.2.1 Effective rate"
                  level={2}
                  margin="p. 4.12"
                  progress={<ProgressFraction done={1} total={3} unit="questions" />}
                />
              </TreeRow>
            </TreeRow>
            <TreeRow
              name="Chapter 5 Collapsed row"
              expanded={Boolean(open.ch5)}
              onToggle={() => toggle("ch5")}
              margin="Pass 1"
              progress={<ProgressFraction done={13} total={13} unit="topics" />}
              aside="8%"
            >
              <TreeRow name="5.1 Annuities" level={1} margin="p. 5.3" />
            </TreeRow>
          </Tree>
        </Panel>
      </Section>
    </>
  );
}

function ToastSections() {
  return (
    <>
      <Section name="Toast" note="One message with an optional action, and an error variant.">
        <div className="gallery-toasts">
          <Toast
            message="Marked 3 topics as studied."
            onDismiss={noop}
            action={{ label: "Undo", onClick: noop }}
          />
          <Toast message="The change was not saved." tone="error" onDismiss={noop} />
        </div>
      </Section>
      <Section name="ToastProvider" note="Holds the toast region once, near the root of the app.">
        <ToastProvider>
          <ToastDemo />
        </ToastProvider>
      </Section>
    </>
  );
}

function ToastDemo() {
  const toast = useToast();
  return (
    <Demo label="Shows a toast that goes away by itself">
      <Button onClick={() => toast.show({ message: "Plan saved." })}>Show a toast</Button>
      <Button onClick={() => toast.show({ message: "Could not reach the server.", tone: "error" })}>
        Show an error toast
      </Button>
    </Demo>
  );
}

const TABLE_COLUMNS = [
  { key: "concept", header: "Concept" },
  { key: "page", header: "Page" },
  { key: "marks", header: "Marks", align: "end" },
] as const;

function SheetSections() {
  return (
    <>
      <Section
        name="SheetSection"
        note="Always labelled as a drafted summary, with its citation line."
      >
        <SheetSection
          number="4.2"
          title="Compound interest"
          citation={
            <>
              Summarises Chapter 4,{" "}
              <SourceCite documentId={9001} page={14} label="pp. 4.10 to 4.13" />
            </>
          }
        >
          <SheetBlock
            title="Idea"
            cite={<SourceCite documentId={9001} page={14} label="p. 4.10" />}
          >
            <p>Interest is added to the balance, so the next period earns interest on interest.</p>
          </SheetBlock>
          <SheetBlock title="Wide block" wide>
            <p>A block can span the whole width of the sheet grid.</p>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="SheetBlock">
        <SheetSection number="4.3" title="Blocks" citation="Invented example, p. 4.14">
          <SheetBlock
            title="With a citation"
            cite={<SourceCite documentId={9001} page={15} label="p. 4.14" />}
          >
            <p>The citation sits beside the title.</p>
          </SheetBlock>
          <SheetBlock title="Without a citation">
            <p>Plain block.</p>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="SourceCite">
        <Demo label="A link to a source page">
          <SourceCite documentId={9001} page={14} label="p. 4.10" />
          <SourceCite documentId={9001} page={15} label="pp. 4.10 to 4.13" />
        </Demo>
      </Section>
      <Section name="WeightBar">
        <SheetSection number="4.4" title="Weightage" citation="Invented example, p. 4.1">
          <SheetBlock title="Share of the paper" wide>
            <WeightBar
              label="Chapter 4"
              share={13.5}
              scaleMax={20}
              note="Bars are scaled to the largest chapter, 20%."
            />
            <WeightBar label="Chapter 5" share={6} scaleMax={20} />
            <WeightBar label="Chapter 6" share={0} scaleMax={20} />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="TermGrid">
        <SheetSection number="4.5" title="Terms" citation="Invented example, p. 4.2">
          <SheetBlock title="Key terms" wide>
            <TermGrid
              label="Key terms"
              terms={[
                { term: "Principal", definition: "The amount borrowed or invested at the start." },
                { term: "Rate", definition: "Interest per period, as a percentage." },
                { term: "Period", definition: "How often interest is added." },
              ]}
            />
          </SheetBlock>
          <SheetBlock title="Recall mode: tap a definition to show it" wide>
            <TermGrid
              label="Key terms in recall mode"
              recall
              terms={[
                { term: "Principal", definition: "The amount borrowed or invested at the start." },
                { term: "Rate", definition: "Interest per period, as a percentage." },
              ]}
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="ComparisonTable">
        <SheetSection number="4.6" title="Compared" citation="Invented example, p. 4.5">
          <SheetBlock title="Simple and compound" wide>
            <ComparisonTable
              caption="Simple and compound interest compared"
              rowHeader="Method"
              columns={["Earns interest on", "Growth"]}
              rows={[
                { label: "Simple", cells: ["Principal only", "Straight line"] },
                { label: "Compound", cells: ["Principal and past interest", "Accelerating"] },
              ]}
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="Flow">
        <SheetSection number="4.7" title="Break-even flow" citation="Invented example, p. 4.8">
          <SheetBlock title="Row" wide>
            <Flow
              label="Break-even steps"
              steps={[
                { id: "fixed", text: "Total fixed cost" },
                { id: "margin", text: "Contribution per unit" },
                { id: "divide", text: "Divide fixed cost by contribution" },
                { id: "units", text: "Break-even units" },
              ]}
            />
          </SheetBlock>
          <SheetBlock title="Tree" wide>
            <Flow
              label="Decision tree"
              layout="tree"
              steps={[
                {
                  id: "start",
                  text: "Is NPV above zero?",
                  children: [
                    { id: "yes", text: "Accept the project" },
                    {
                      id: "no",
                      text: "Check the discount rate",
                      children: [{ id: "rate", text: "Rate too high: revisit" }],
                    },
                  ],
                },
              ]}
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="Formula" note="Real MathML, rendered with Temml at development time.">
        <SheetSection number="4.8" title="Formulas" citation="Invented example, p. 4.12">
          <SheetBlock title="Display" wide>
            <Formula mathml={COMPOUND} label="Compound interest" />
            <Formula mathml={NPV} label="Net present value" />
          </SheetBlock>
          <SheetBlock title="Inline" wide>
            <p>
              The effective rate is <Formula display={false} mathml={RATE} label="Effective rate" />{" "}
              when interest compounds n times a year.
            </p>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="WorkedExample">
        <SheetSection number="4.9" title="Worked example" citation="Invented example, p. 4.12">
          <SheetBlock title="Example" wide>
            <WorkedExample
              title="Growth of a deposit"
              cite={<SourceCite documentId={9001} page={14} label="p. 4.12" />}
              given="A deposit of 10,000 earns 8% a year, compounded yearly, for 2 years."
              steps={["Year 1: 10,000 × 1.08 = 10,800", "Year 2: 10,800 × 1.08 = 11,664"]}
              answer="11,664"
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section
        name="Entries"
        note="A journal entry: debits at the margin, credits indented with To."
      >
        <SheetSection number="4.11" title="Journal entries" citation="Invented example, p. 4.14">
          <SheetBlock title="Record a sale" wide>
            <Entries
              caption="Record a sale for cash"
              lines={[
                { side: "dr", account: "Cash", amount: "11,664" },
                { side: "cr", account: "Sales", amount: "11,664" },
              ]}
              narration="Sale for cash"
              cite={<SourceCite documentId={9001} page={14} label="p. 4.14" />}
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="KeyIdea">
        <SheetSection number="4.12" title="Key idea" citation="Invented example, p. 4.2">
          <SheetBlock title="Callout" wide>
            <KeyIdea cite={<SourceCite documentId={9001} page={14} label="p. 4.2" />}>
              Interest is earned on the balance, not only on the amount first paid in.
            </KeyIdea>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="Pitfall">
        <SheetSection number="4.13" title="Pitfall" citation="Invented example, p. 4.3">
          <SheetBlock title="Callout" wide>
            <Pitfall cite={<SourceCite documentId={9001} page={14} label="p. 4.3" />}>
              Using the nominal rate where the effective rate is asked.
            </Pitfall>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="MemoryAid" note="Not in the source, so it is always labelled Memory aid.">
        <SheetSection number="4.14" title="Memory aid" citation="Invented example">
          <SheetBlock title="Mnemonic" wide>
            <MemoryAid form="mnemonic" encodes="Encodes block 4.1.">
              Pay, Rate, Time: the three things compound interest needs.
            </MemoryAid>
          </SheetBlock>
          <SheetBlock title="Analogy" wide>
            <MemoryAid form="analogy">
              A snowball: each roll picks up more snow than the last.
            </MemoryAid>
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="Printed">
        <SheetSection number="4.15" title="Printed differently" citation="Invented example, p. 4.5">
          <SheetBlock title="Source and standard" wide>
            <Printed
              printed="Interest = Rate x Principal / Time"
              standard="Interest = Principal x Rate x Time"
              cite={<SourceCite documentId={9001} page={15} label="p. 4.5" />}
            />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="ExamStrip">
        <SheetSection number="4.16" title="Exam strip" citation="Invented example">
          <SheetBlock title="Asked" wide>
            <ExamStrip
              attempts={2}
              ofAttempts={6}
              marks="14"
              questions={[
                { key: 1, label: "Q4(b)", attempt: "May 2026", marks: "8", href: "/design" },
                { key: 2, label: "Q2(a)", attempt: "Nov 2025", marks: "6", href: "/design" },
              ]}
            />
          </SheetBlock>
          <SheetBlock title="Not asked" wide>
            <ExamStrip attempts={0} ofAttempts={6} marks="0" questions={[]} scope="section 2" />
          </SheetBlock>
        </SheetSection>
      </Section>
      <Section name="ExaminerSaid" note="Verbatim, with a link to its question.">
        <ExaminerSaid
          text="Invented comment: candidates compared the two rates but did not state which applied."
          source="Q4(b), May 2026"
          href="/design"
        />
      </Section>
      <Section name="ExamHook" note="Amber, used only on revision sheets.">
        <SheetSection number="4.10" title="Exam hook" citation="Invented example, p. 4.13">
          <SheetBlock title="Hook" wide>
            <ExamHook cite={<SourceCite documentId={9001} page={14} label="p. 4.13" />}>
              Questions often give a nominal rate and ask for the effective rate. Convert first.
            </ExamHook>
          </SheetBlock>
        </SheetSection>
      </Section>
    </>
  );
}

export default function DesignGallery() {
  const [badgePass] = useState<(1 | 2 | 3 | 4)[]>([1, 2, 3, 4]);
  return (
    <main className="main" id="main" tabIndex={-1}>
      <Page
        title="Design system"
        context="Every component in every state, in the ledger look. All content here is invented."
        margin="Design"
        actions={<ThemeControl />}
      >
        <Section
          name="Page"
          note="The frame of this page: title, a line of context, a margin note and actions beside the title."
        >
          <p className="gallery-note">The margin note for this page reads Design.</p>
        </Section>
        <Section
          name="Panel"
          note="A section with a 2 px ink top rule. Rows inside keep their notes in the margin column."
        >
          <Panel title="Revisions due" margin="9 Dec" aside="Three items">
            <MarginRow note="9 Dec">Review compound interest</MarginRow>
            <MarginRow note={<b>Overdue</b>}>Revisit effective rate</MarginRow>
            <MarginRow note="p. 4.12">Re-read the worked example</MarginRow>
          </Panel>
        </Section>
        <Section
          name="MarginRow"
          note="Any row with a note an accountant would write in the margin."
        >
          <MarginRow note="Pass 1">First read of Chapter 4</MarginRow>
          <MarginRow note="12 marks">Question on break-even analysis</MarginRow>
          <MarginRow>A row with no note keeps the column empty</MarginRow>
        </Section>
        <ButtonSection />
        <Section name="ButtonLink" note="Navigation that looks like a button.">
          <Demo label="Primary, secondary and quiet">
            <ButtonLink href="/design">Sign in with Google</ButtonLink>
            <ButtonLink href="/design" variant="secondary">
              Open library
            </ButtonLink>
            <ButtonLink href="/design" variant="quiet">
              Learn more
            </ButtonLink>
          </Demo>
        </Section>
        <Section name="IconButton">
          <Demo label="Icon only, named for screen readers and as a tooltip">
            <IconButton label="Close panel" icon="close" />
            <IconButton label="Open source" icon="external" />
            <IconButton label="Unavailable" icon="settings" disabled />
          </Demo>
        </Section>
        <Section name="Icon">
          <div className="demo-icons">
            {ICONS.map((name) => (
              <span key={name}>
                <Icon name={name} />
                <small>{name}</small>
              </span>
            ))}
          </div>
        </Section>
        <Section name="Badge">
          <Demo label="Outdated and auto">
            <Badge kind="outdated" />
            <Badge kind="auto" />
          </Demo>
          <Demo label="Passes one to four">
            {badgePass.map((pass) => (
              <Badge key={pass} kind="pass" pass={pass} />
            ))}
          </Demo>
        </Section>
        <Section
          name="ProgressFraction"
          note="A complete fraction gets the accountant's double rule."
        >
          <Demo label="Partial, complete and empty">
            <ProgressFraction done={7} total={12} unit="topics" />
            <ProgressFraction done={13} total={13} unit="topics" />
            <ProgressFraction done={0} total={0} unit="topics" />
          </Demo>
        </Section>
        <FieldsSection />
        <TreeSections />
        <Section
          name="Table"
          note="Scrolls inside its own box, so the page never scrolls sideways."
        >
          <Demo label="With rows" stack>
            <Table
              caption="Questions in Chapter 4"
              columns={TABLE_COLUMNS}
              rows={[
                { key: 1, cells: { concept: "Simple interest", page: "p. 4.3", marks: "5" } },
                { key: 2, cells: { concept: "Compound interest", page: "p. 4.12", marks: "8" } },
                { key: 3, cells: { concept: "Effective rate", page: "p. 4.15", marks: "12" } },
              ]}
            />
          </Demo>
          <Demo label="Empty" stack>
            <Table
              caption="Questions in Chapter 9"
              columns={TABLE_COLUMNS}
              rows={[]}
              empty={
                <EmptyState title="No questions yet">
                  Questions appear after the chapter is imported.
                </EmptyState>
              }
            />
          </Demo>
        </Section>
        <TabsSection />
        <Section name="TextLink" note="In prose, underlined; quiet in dense rows until hover.">
          <Demo label="Prose and quiet">
            <p>
              Read the <TextLink to="/design">source page</TextLink> first.
            </p>
            <TextLink to="/design" quiet>
              Practise
            </TextLink>
          </Demo>
        </Section>
        <Section name="StatList" note="Each figure with what it counts, on one line.">
          <StatList
            label="Sample summary"
            items={[
              { value: "143", label: "study days before the exam" },
              { value: "160", label: "pages a day of capacity" },
              { value: "5,268", label: "entries covering 16,109 pages" },
            ]}
          />
        </Section>
        <Section name="Columns" note="Two halves of a laptop screen; stacks below 1000 px.">
          <Columns
            start={<p>The one thing to do next.</p>}
            end={<p>Everything else for the day, one line each.</p>}
          />
        </Section>
        <Section
          name="SplitPane"
          note="Extracted text beside its source page; stacks below 900 px."
        >
          <SplitPane
            startLabel="Extracted text"
            endLabel="Source page"
            start={
              <div className="reading">
                <p>
                  Compound interest is interest calculated on the initial principal and also on the
                  accumulated interest of previous periods.
                </p>
                <p>The amount after n periods grows by the same factor each period.</p>
              </div>
            }
            end={<div className="page-box">Source page placeholder, p. 4.12</div>}
          />
        </Section>
        <Section name="EmptyState">
          <Demo label="With an action" stack>
            <EmptyState
              title="Nothing due today"
              action={<Button variant="secondary">Open the plan</Button>}
            >
              Revisions appear here when they fall due.
            </EmptyState>
          </Demo>
          <Demo label="Title only" stack>
            <EmptyState title="No mock tests yet" />
          </Demo>
        </Section>
        <Section name="ProblemMessage">
          <Demo label="A rejected request (422)" stack>
            <ProblemMessage
              error={
                new ApiProblem({
                  status: 422,
                  code: "validation_error",
                  title: "Check the form",
                  detail: "Hours per week must be at least 1.",
                })
              }
              onRetry={noop}
            />
          </Demo>
          <Demo label="A server problem (500)" stack>
            <ProblemMessage
              error={
                new ApiProblem({
                  status: 500,
                  code: "server_error",
                  title: "Server error",
                  detail: "Something failed on our side.",
                })
              }
              onRetry={noop}
            />
          </Demo>
          <Demo label="No connection" stack>
            <ProblemMessage error={new TypeError("Failed to fetch")} onRetry={noop} />
          </Demo>
        </Section>
        <Section name="Skeleton">
          <Demo label="Text" stack>
            <Skeleton label="Loading text" />
          </Demo>
          <Demo label="Rows" stack>
            <Skeleton label="Loading rows" variant="rows" lines={4} />
          </Demo>
          <Demo label="Block" stack>
            <Skeleton label="Loading block" variant="block" />
          </Demo>
        </Section>
        <Section name="KeyboardShortcut">
          <Demo label="One key, and a combination">
            <KeyboardShortcut keys={["?"]}>Show shortcuts</KeyboardShortcut>
            <KeyboardShortcut keys={["Ctrl", "K"]}>Search</KeyboardShortcut>
          </Demo>
        </Section>
        <DialogSection />
        <ConfirmDialogSection />
        <ToastSections />
        <SheetSections />
      </Page>
    </main>
  );
}
