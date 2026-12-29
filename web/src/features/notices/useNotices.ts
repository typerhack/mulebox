// Every notice on the page, in the panel's order: what stops work, what waits for an answer,
// what is to know, what was done lately. One list, read by the header's mark (the count and
// the worst level), the panel, and the line kept in sight for what stops work.

import { GROUPS, rankOf, split, tally, type Tally } from "../../lib/notices";
import { pausesOf } from "../../lib/pauses";
import { lowNodes } from "../../lib/storage";
import { useStore } from "../../lib/store";
import { decidedStore, useAllowed, useWaiting } from "../../state/asks";
import { tickStore, useMachines, useQueue } from "../../state/live";
import { doneStore, hiddenStore } from "../../state/notices";
import { useStorage } from "../../state/storage";
import { useRetired } from "../../state/retired";
import { retireNotices } from "../retired/retireNotices";
import { askNotices } from "../asks/AskNotices";
import { doneNotices } from "../asks/DoneNotices";
import { healthNotices } from "../machines/Health";
import { pauseNotices } from "../pauses/PauseNotices";
import { internetNotices } from "../internet/internetNotices";
import { pickNotices } from "../placement/pickNotices";
import { orderNotices } from "../placement/OrderAskRow";
import { useOrderAsks } from "../../state/orderAnswers";
import { usePickAsks } from "../../state/pickAnswers";
import { usePasswordAsk } from "../../state/password";
import { decoyNotices, decoyOffNotices } from "../remote/decoyNotices";
import { trustNotices } from "../remote/trustNotices";
import { routeStore } from "../../state/route";
import { passwordNotices } from "../password/passwordNotices";
import { useAccessNews, usePermissionAsks } from "../../state/permission";
import { permissionNotices } from "../permission/permissionNotices";
import type { Notice } from "./NoticeRow";
import { idleNotices, lowNotices, offlineNotices, stepNotices } from "./sources";

export interface Notices { shown: Notice[]; put: Notice[]; tally: Tally }

export function useNotices(): Notices {
  const panel = useMachines(), machines = panel?.machines ?? [];
  const snapshot = useQueue();
  const { body } = useStorage();
  const retired = useRetired().body;
  const picks = usePickAsks(), orders = useOrderAsks(), password = usePasswordAsk();
  const permissions = usePermissionAsks(), access = useAccessNews();
  const waiting = useWaiting(), allowed = useAllowed();
  const route = useStore(routeStore);
  const decided = useStore(decidedStore), said = useStore(doneStore), hidden = useStore(hiddenStore);
  useStore(tickStore);   // a hidden notice comes back when its day comes
  const all = [
    ...healthNotices(machines), ...offlineNotices(machines), ...internetNotices(machines), ...lowNotices(lowNodes(body)),
    ...decoyNotices(panel?.decoys_used ?? []), ...permissionNotices(permissions, access), ...askNotices(waiting), ...pickNotices(picks), ...orderNotices(orders), ...passwordNotices(password), ...idleNotices(body),
    ...stepNotices(panel?.notices ?? []), ...decoyOffNotices(panel?.decoys_off ?? []), ...trustNotices(route, Date.now() / 1000), ...retireNotices(retired?.auto, Boolean(retired?.editable)), ...pauseNotices(pausesOf(snapshot), snapshot, machines),
    ...doneNotices(decided, allowed, said),
  ];
  const order = GROUPS.map((group) => group.id);
  // Within a group the worse comes first; otherwise each source's own order holds.
  const sorted = [...all].sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group) || rankOf(b.level) - rankOf(a.level));
  const { shown, put } = split(sorted, hidden, Date.now() / 1000);
  return { shown, put, tally: tally(shown) };
}
