// Work Docker did for a job that its cores and memory leave out (worker/unseen_work.py): a build
// Docker makes in its own service, or a container nothing ties to the job. Missing or empty says
// nothing: nobody watched, or there was none.

export const isPartly = (unseen: string[] | null | undefined): unseen is string[] => Boolean(unseen?.length);

const SAYS: Record<string, string> = {
  "docker build": "Docker builds images for it",
  "docker run": "It starts containers of its own",
};

// "Docker builds images for it (seen: docker build), which mulebox cannot count."
export function unseenWhy(unseen: string[]): string {
  const first = unseen.map((kind) => SAYS[kind]).filter(Boolean);
  const words = first.length === 2 ? "It builds images and starts containers of its own" : first[0] ?? "Docker does work for it";
  return `${words} (seen: ${unseen.join(", ")}), which mulebox cannot count.`;
}
