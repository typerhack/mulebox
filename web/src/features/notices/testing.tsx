// What the notices' tests share: the list as the panel shows it, always open, so a test reads a
// group by its name ("To answer") without pressing the mark; and the stores back to empty.

import { screen } from "@testing-library/react";

import { doneStore, hiddenStore, lowReviewStore, openStore, toastStore } from "../../state/notices";
import { NoticesList } from "./NoticesList";
import { useNotices } from "./useNotices";

export const OpenNotices = () => <NoticesList shown={useNotices().shown} />;

export const group = (name: string) => screen.getByRole("list", { name });
export const noGroup = (name: string) => screen.queryByRole("list", { name }) === null;
export const mark = () => screen.getByRole("button", { name: /^Notices: / });

export function resetNotices() {
  openStore.set(false);
  hiddenStore.set({});
  lowReviewStore.set(null);
  toastStore.set([]);
  doneStore.set([]);
}
