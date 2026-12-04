// Turns what someone typed into "Capture a thought" into a note the API accepts.
// The first non-empty line becomes the title; the whole text is the content.

const MAX_TITLE = 80;

export function noteFromCapture(text: string): { title: string; content: string } | null {
  const content = text.trim();
  if (!content) return null;

  const firstLine = content.split("\n").find((line) => line.trim() !== "")!.trim();
  if (firstLine.length <= MAX_TITLE) return { title: firstLine, content };

  // Cut at the last word boundary that fits, then mark the cut.
  const slice = firstLine.slice(0, MAX_TITLE);
  const lastSpace = slice.lastIndexOf(" ");
  const cut = lastSpace > MAX_TITLE / 2 ? slice.slice(0, lastSpace) : slice;
  return { title: `${cut.trimEnd()}…`, content };
}
