// Where the review of a node's low disk lives: on the page, open while `lowReviewStore` names
// a node, so it stays open when the notices panel that opened it closes under it.

import { lowNodes } from "../../lib/storage";
import { useStore } from "../../lib/store";
import { lowReviewStore, markRef } from "../../state/notices";
import { useStorage } from "../../state/storage";
import { ReviewWindow } from "../storage/ReviewWindow";

export function LowReviewHost() {
  const reviewing = useStore(lowReviewStore);
  const { body } = useStorage();
  const found = lowNodes(body).find((node) => node.node === reviewing);
  if (!found?.report || !body) return null;
  return (
    <ReviewWindow node={found.node} body={body} report={found.report} now={Date.now() / 1000} opener={markRef}
      onClose={() => lowReviewStore.set(null)} />
  );
}
