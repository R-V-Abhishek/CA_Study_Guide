/**
 * Shared feature components (F1/F2 contract 4). Props are frozen in L0; F1 lane A owns their
 * look and behaviour, and a props change goes through the integrator. Unlike `ui/`, these
 * fetch their own data. API types are not re-exported: alias them from `api/client.ts`
 * (`Schemas["ItemDetail"]`).
 */
export { ConceptPicker, type ConceptPickerProps } from "./concepts/ConceptPicker";
export { ConceptTree, type ConceptTreeProps } from "./concepts/ConceptTree";
export { AnswerText, type AnswerTextProps } from "./items/AnswerText";
export { answerBlocks, isFigure, type AnswerBlock } from "./items/answerLayout";
export { itemLabel } from "./items/itemLabel";
export { ItemView, NO_ANSWER, type ItemViewProps } from "./items/ItemView";
export { pageImageUrl, RENDER_SCALE, SourcePage, type SourcePageProps } from "./items/SourcePage";
