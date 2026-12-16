// A question Storage asks the owner: an idle project, "Clean or retire it?". Said in full, with
// what it holds and what each answer does, and answered where it stands: Keep it marks the
// project kept (no rule removes it, and the question stops), Clean it lists what goes first
// (CleanConfirm) and only its red button removes; Retire it does the same with RetireConfirm
// (M33.4), and a retired project asks nothing more. The Storage page's Overview shows these as its first block;
// any other place (the notification center) can show the same ones with `StorageQuestions`, or
// one with `StorageQuestion`: they read and change the one copy in state/storage.ts, so a
// question answered in one place leaves every place, and an answer on its way (sending, failed)
// is in state/storageAnswers.ts, so it shows wherever the question is drawn.

import { Archive, Lightbulb, Pin, Trash2, Unplug } from "lucide-react";
import { useRef, useState } from "react";

import { bytes, plural } from "../../lib/format";
import { foldersSize, type StorageBody } from "../../lib/storage";
import { questionText, storageQuestions, type StorageQuestionItem } from "../../lib/storageQuestions";
import { useStorage } from "../../state/storage";
import { cleanProject, keepProject, listAnswer, useAnswer } from "../../state/storageAnswers";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { RetireConfirm } from "../retired/RetireConfirm";
import { CleanConfirm } from "./CleanConfirm";

// What the project holds on the node the question names, and what each answer does.
function holds({ found, size }: StorageQuestionItem): string {
  const folders = found.folders.length;
  const what = folders ? `${bytes(foldersSize(found) + found.home)} in ${plural(folders, "branch folder")}` : bytes(size);
  const caches = found.caches > 0 ? ` and ${bytes(found.caches)} of package caches, which stay` : "";
  return `It holds ${what}${caches}. Cleaning removes its folders and repository on every node; retiring also takes it out of the everyday lists and frees its caches. Its job history stays either way, and its next job sets it up from nothing. Keeping it stops the question.`;
}

export function StorageQuestion({ question, body }: { question: StorageQuestionItem; body: StorageBody }) {
  const name = question.project, away = question.offline;
  // The answer on its way is the store's (state/storageAnswers.ts), so it outlives this card.
  const { busy, problem, listing } = useAnswer(name);
  const cleanButton = useRef<HTMLButtonElement>(null), retireButton = useRef<HTMLButtonElement>(null);
  const [retiring, setRetiring] = useState(false);
  const close = () => { listAnswer(name, false); cleanButton.current?.focus(); };  // the focus goes back to what opened the list
  const stopRetiring = () => { setRetiring(false); retireButton.current?.focus(); };

  return (
    <div role="group" aria-label={`To decide: ${name}`} className="grid min-w-0 gap-2 rounded-m border border-warning bg-warning-soft p-3">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
        <Lightbulb aria-hidden className="status-icon mt-px size-icon flex-none self-start text-warning" />
        <p className="min-w-0 flex-1 basis-col-m wrap-anywhere">
          <strong className="font-semibold">{questionText(question)}</strong>{" "}
          <span className="text-ink-2">{holds(question)}</span>
        </p>
        {body.editable ? (
          <span className="flex flex-wrap gap-2">
            <Button disabled={busy !== null} onClick={() => void keepProject(name)}>
              <Pin aria-hidden className="size-icon-s" />{busy === "keep" ? "Keeping" : "Keep it"}
            </Button>
            <Button ref={cleanButton} disabled={busy !== null} aria-expanded={listing} onClick={() => { setRetiring(false); listAnswer(name, !listing); }}>
              <Trash2 aria-hidden className="size-icon-s" />{busy === "clean" ? "Cleaning" : "Clean it"}
            </Button>
            <Button ref={retireButton} disabled={busy !== null} aria-expanded={retiring} onClick={() => { listAnswer(name, false); setRetiring(!retiring); }}>
              <Archive aria-hidden className="size-icon-s" />Retire it
            </Button>
          </span>
        ) : (
          <p className="min-w-0 basis-full text-sm text-ink-2 wrap-anywhere">
            <WithCode text={`This dashboard's controls are off. From a dev machine: \`mulebox project keep ${name}\` or \`mulebox project reset ${name}\`.`} />
          </p>
        )}
      </div>
      {away.length > 0 && (
        <p className="flex min-w-0 items-start gap-2 text-sm font-medium wrap-anywhere">
          <Unplug aria-hidden className="status-icon mt-px size-icon-s flex-none text-ink-2" />
          {away.join(", ")} {away.length === 1 ? "is" : "are"} offline: cleaning cannot reach {away.length === 1 ? "it" : "them"} until{" "}
          {away.length === 1 ? "it is" : "they are"} back online. Keeping the project works now.
        </p>
      )}
      {problem && !listing && <p role="alert" className="text-sm font-semibold wrap-anywhere">{problem}</p>}
      {retiring && <RetireConfirm project={name} onCancel={stopRetiring} onDone={() => setRetiring(false)} />}
      {listing && (
        <CleanConfirm body={body} project={question.found} folder={null} reset busy={busy !== null} problem={problem}
          onRemove={() => void cleanProject(name)} onCancel={close} />
      )}
    </div>
  );
}

// Every question that waits, the ones of `first` (the node in view) in its words. Nothing when
// none waits.
export function StorageQuestions({ first }: { first?: string | null }) {
  const { body } = useStorage();
  const questions = storageQuestions(body, first);
  if (!body || !questions.length) return null;
  return <>{questions.map((question) => <StorageQuestion key={question.project} question={question} body={body} />)}</>;
}
