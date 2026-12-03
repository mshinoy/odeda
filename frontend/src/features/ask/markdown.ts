// A small, safe reader for the answer's light formatting: headings, bullet and numbered lists,
// paragraphs, **bold**, *italic* and `code`. It produces data, never HTML, so nothing the model
// writes can inject markup. Pure, so it is tested.

export interface Span {
  text: string;
  bold?: boolean;
  italic?: boolean;
  code?: boolean;
}

export type Block =
  | { kind: "p"; spans: Span[] }
  | { kind: "h"; spans: Span[] }
  | { kind: "ul" | "ol"; items: Span[][] };

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;

export function parseInline(text: string): Span[] {
  const spans: Span[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    const i = m.index ?? 0;
    if (i > last) spans.push({ text: text.slice(last, i) });
    const tok = m[0];
    if (tok.startsWith("**")) spans.push({ text: tok.slice(2, -2), bold: true });
    else if (tok.startsWith("`")) spans.push({ text: tok.slice(1, -1), code: true });
    else spans.push({ text: tok.slice(1, -1), italic: true });
    last = i + tok.length;
  }
  if (last < text.length) spans.push({ text: text.slice(last) });
  return spans;
}

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBER = /^\s*\d+[.)]\s+(.*)$/;
const HEADING = /^\s*#{1,6}\s+(.*)$/;

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  const flush = () => {
    if (para.length) blocks.push({ kind: "p", spans: parseInline(para.join(" ")) });
    para = [];
  };
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    const bullet = BULLET.exec(line);
    const number = NUMBER.exec(line);
    const heading = HEADING.exec(line);
    // A line that is only **Title** stands as a heading.
    const bare = /^\s*\*\*([^*]+)\*\*:?\s*$/.exec(line);
    const title = heading?.[1] ?? bare?.[1];
    const listed = bullet?.[1] ?? number?.[1];
    if (line.trim() === "") {
      flush();
    } else if (title !== undefined) {
      flush();
      blocks.push({ kind: "h", spans: parseInline(title) });
    } else if (listed !== undefined) {
      flush();
      const kind = bullet ? "ul" : "ol";
      const item = parseInline(listed);
      const prev = blocks[blocks.length - 1];
      if (prev && prev.kind === kind) prev.items.push(item);
      else blocks.push({ kind, items: [item] });
    } else {
      para.push(line.trim());
    }
  }
  flush();
  return blocks;
}
