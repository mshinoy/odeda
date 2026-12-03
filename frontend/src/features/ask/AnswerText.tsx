import { Fragment } from "react";
import { parseBlocks, type Span } from "@/features/ask/markdown";

function Spans({ spans }: { spans: Span[] }) {
  return (
    <>
      {spans.map((s, i) => {
        if (s.code) return <code key={i} className="bg-muted rounded px-1 text-[0.85em]">{s.text}</code>;
        if (s.bold) return <strong key={i}>{s.text}</strong>;
        if (s.italic) return <em key={i}>{s.text}</em>;
        return <Fragment key={i}>{s.text}</Fragment>;
      })}
    </>
  );
}

/** An answer with its light formatting shown: headings, lists, bold. */
export function AnswerText({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-2.5 leading-relaxed">
      {parseBlocks(text).map((b, i) => {
        if (b.kind === "h")
          return (
            <h3 key={i} className="mt-1 text-sm font-semibold">
              <Spans spans={b.spans} />
            </h3>
          );
        if (b.kind === "p")
          return (
            <p key={i}>
              <Spans spans={b.spans} />
            </p>
          );
        const List = b.kind === "ul" ? "ul" : "ol";
        return (
          <List key={i} className={`flex flex-col gap-1.5 pl-5 ${b.kind === "ul" ? "list-disc" : "list-decimal"}`}>
            {b.items.map((it, j) => (
              <li key={j}>
                <Spans spans={it} />
              </li>
            ))}
          </List>
        );
      })}
    </div>
  );
}
