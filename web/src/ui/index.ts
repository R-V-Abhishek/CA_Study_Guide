/**
 * The design system's public API (F0 contract 7). Every component and its props type is
 * exported here. Props are frozen: lane A owns how components look and behave, and a props
 * change goes through the integrator. The /design gallery shows every component export
 * (a function whose name starts with a capital letter) in every state; a test compares counts.
 */
export { Badge, PASS_LABELS, type BadgeProps, type PassNo } from "./Badge";
export {
  Button,
  ButtonLink,
  IconButton,
  type ButtonLinkProps,
  type ButtonProps,
  type IconButtonProps,
} from "./Button";
export { ConfirmDialog, Dialog, type ConfirmDialogProps, type DialogProps } from "./Dialog";
export {
  CheckboxField,
  CheckboxGroup,
  SelectField,
  TextField,
  type CheckboxFieldProps,
  type CheckboxGroupProps,
  type FieldOption,
  type SelectFieldProps,
  type TextFieldProps,
} from "./Field";
export { Icon, type IconName, type IconProps } from "./Icon";
export {
  Columns,
  MarginRow,
  Page,
  Panel,
  type ColumnsProps,
  type MarginRowProps,
  type PageProps,
  type PanelProps,
} from "./Layout";
export { ProgressFraction, type ProgressFractionProps } from "./ProgressFraction";
export { SplitPane, type SplitPaneProps } from "./SplitPane";
export { StatList, type StatListProps } from "./StatList";
export {
  EmptyState,
  KeyboardShortcut,
  ProblemMessage,
  Skeleton,
  type EmptyStateProps,
  type KeyboardShortcutProps,
  type ProblemMessageProps,
  type SkeletonProps,
} from "./States";
export { Table, type TableColumn, type TableProps, type TableRow } from "./Table";
export { Tabs, type TabItem, type TabsProps } from "./Tabs";
export { TextLink, type TextLinkProps } from "./TextLink";
export {
  Toast,
  ToastProvider,
  useToast,
  type ToastAction,
  type ToastOptions,
  type ToastProps,
  type ToastProviderProps,
  type ToastTone,
} from "./Toast";
export { Tree, TreeRow, type TreeProps, type TreeRowProps } from "./Tree";

// Revision-sheet components (F0-5): presentational only, no data fetching.
export {
  ComparisonTable,
  Entries,
  ExamHook,
  ExamStrip,
  ExaminerSaid,
  Flow,
  Formula,
  KeyIdea,
  MemoryAid,
  Pitfall,
  Printed,
  TermGrid,
  WeightBar,
  WorkedExample,
  type ComparisonTableProps,
  type EntriesProps,
  type ExamHookProps,
  type ExamStripProps,
  type ExaminerSaidProps,
  type KeyIdeaProps,
  type MemoryAidProps,
  type PitfallProps,
  type PrintedProps,
  type FlowProps,
  type FlowStep,
  type FormulaProps,
  type TermGridProps,
  type WeightBarProps,
  type WorkedExampleProps,
} from "./sheet/Blocks";
export {
  SheetBlock,
  SheetSection,
  type SheetBlockProps,
  type SheetSectionProps,
} from "./sheet/SheetSection";
export { SourceCite, type SourceCiteProps } from "./sheet/SourceCite";
export { richText } from "./sheet/richText";
