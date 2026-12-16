// Storage's questions, without React: an idle project asks whether to clean it. One question
// per project, whichever nodes it is idle on, as cleaning or keeping it holds on every node.
// The Storage page's Overview and the notification center both show these, and the count on
// the header's Storage entry is their number; answered in one place a question leaves all.

import { plural } from "./format";
import { suggestions, type Project, type StorageBody } from "./storage";

export interface StorageQuestionItem {
  project: string;
  node: string;            // the node the words name: `first` when the project is idle there, else where it holds most
  others: string[];        // other nodes it is idle on
  offline: string[];       // of all those, the ones offline now: a clean cannot reach them
  days: number | null;     // days with no job on `node`; null when the node never saw one
  size: number;
  found: Project;          // the project as `node`'s report has it
}

export function storageQuestions(body: StorageBody | null, first?: string | null): StorageQuestionItem[] {
  const all = (body?.nodes ?? []).flatMap((node) => suggestions(node.report, body).map((idle) => ({ node, idle })));
  const names = [...new Set(all.map((one) => one.idle.project))];
  return names.map((project) => {
    const mine = all.filter((one) => one.idle.project === project).sort((a, b) => b.idle.size - a.idle.size);
    const { node, idle } = mine.find((one) => one.node.node === first) ?? mine[0];
    return {
      project, node: node.node, others: mine.map((one) => one.node.node).filter((name) => name !== node.node),
      offline: mine.filter((one) => !one.node.online).map((one) => one.node.node),
      days: idle.days, size: idle.size,
      found: node.report?.projects.find((p) => p.project === project) ?? { project, home: idle.size, caches: 0, folders: [] },
    };
  });
}

// The question, as one sentence.
export function questionText(question: StorageQuestionItem): string {
  const since = question.days === null ? `has no job on record on ${question.node}`
    : `has run no job on ${question.node} for ${plural(question.days, "day")}`;
  const also = question.others.length ? ` (idle on ${question.others.join(", ")} too)` : "";
  return `${question.project} ${since}${also}. Clean or retire it?`;
}
