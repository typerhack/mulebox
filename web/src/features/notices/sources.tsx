// The notices that have no feature of their own to come from: what is out of step between the
// node, its workers and the dev machines (dashboard/notices.py), each with the command that
// fixes it; a node under its free-space reserve with nothing left for the cleanup rules to
// remove, where the owner decides what goes (features/storage/ReviewWindow.tsx); the idle
// projects Storage asks about (features/storage/StorageQuestion.tsx); and no node online at all.

import { Lightbulb, OctagonAlert, PowerOff, TriangleAlert } from "lucide-react";

import { bytes, codeParts } from "../../lib/format";
import type { NodeStorage, StorageBody } from "../../lib/storage";
import { storageQuestions } from "../../lib/storageQuestions";
import type { Machine, Notice as Step } from "../../lib/types";
import { lowReviewStore, markRef, openStore } from "../../state/notices";
import { Button, LinkButton } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { CopyWords } from "../../ui/Copy";
import { StorageQuestion } from "../storage/StorageQuestion";
import { NoticeBody, type Notice } from "./NoticeRow";

// A worker out of step can fail jobs (danger); a dev machine's jobs still run (warning).
export function stepNotices(items: Step[]): Notice[] {
  return items.map((item): Notice => {
    const danger = item.level === "danger", command = codeParts(item.fix).find((part) => part.code)?.text;
    return {
      id: `step:${item.kind}:${item.name ?? item.text}`, group: "know", level: danger ? "danger" : "warning", hideable: !danger,
      Icon: danger ? OctagonAlert : TriangleAlert,
      content: (
        <NoticeBody head={<WithCode text={item.text} />} rest={<WithCode text={item.fix} />}>
          {command && <CopyWords text={command}>Copy the command</CopyWords>}
        </NoticeBody>
      ),
    };
  });
}

function review(node: string) {
  lowReviewStore.set(node);
  openStore.set(false);   // the window opens over the page; the mark gets the focus back
  markRef.current?.focus();
}

export function lowNotices(nodes: NodeStorage[]): Notice[] {
  return nodes.flatMap(({ node, report }): Notice[] => {
    if (!report?.short) return [];
    const { short, disk } = report, offers = short.folders.length > 0;
    return [{
      id: `low:${node}`, group: "stops", level: "warning", Icon: TriangleAlert,
      content: (
        <NoticeBody head={`${node} has ${bytes(disk.free)} free, ${bytes(short.need)} under its reserve of ${bytes(disk.reserve)}.`}
          rest={`The cleanup has nothing left to remove on its own. ${offers
            ? `mulebox can free up to ${bytes(short.could_free)} if you say so; jobs keep running meanwhile.`
            : "No branch folder is left to offer: free space some other way, or lower the reserve in the node's settings."}`}>
          {offers && <Button aria-haspopup="dialog" onClick={() => review(node)}>Review what goes</Button>}
        </NoticeBody>
      ),
    }];
  });
}

// Storage's questions (M33.6, part 3): the same StorageQuestion as the first block of Storage's
// Overview, from the same list, so one answered in either place leaves both. It brings its own
// box and lightbulb, so its row adds none.
export function idleNotices(body: StorageBody | null): Notice[] {
  if (!body) return [];
  return storageQuestions(body).map((question): Notice => ({
    id: `idle:${question.project}`, group: "answer", level: "warning", hideable: true, bare: true, Icon: Lightbulb,
    content: <StorageQuestion question={question} body={body} />,
  }));
}

// Nodes are known and none is online: nothing can start anywhere.
export function offlineNotices(machines: Machine[]): Notice[] {
  if (!machines.length || machines.some((machine) => machine.state !== "offline")) return [];
  return [{
    id: "offline", group: "stops", level: "danger", Icon: PowerOff,
    content: (
      <NoticeBody head={machines.length === 1 ? `${machines[0].name} is offline.` : `All ${machines.length} nodes are offline.`}
        rest="Jobs wait in line until a node is back.">
        <LinkButton href="#/machines">Open Machines</LinkButton>
      </NoticeBody>
    ),
  }];
}
