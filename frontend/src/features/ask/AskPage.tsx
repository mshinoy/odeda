import { AnswerText } from "@/features/ask/AnswerText";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  useAskAssistant,
  useAssistantConfig,
  type AssistantMessage,
} from "@/api/queries/useAssistant";
import { SectionCard } from "@/components/SectionCard";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { EXAMPLES, lookedAt, privacyLine } from "@/features/ask/askView";

interface Turn extends AssistantMessage {
  looked?: string;
  error?: boolean;
}

/**
 * Ask your data. The assistant calls read-only functions over the same numbers the pages
 * show, and every answer says which it looked at. A cause it gives is a hypothesis.
 */
export function AskPage() {
  const config = useAssistantConfig();
  const ask = useAskAssistant();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [turns, ask.isPending]);

  const cfg = config.data;
  if (cfg && !cfg.configured) {
    return (
      <SectionCard title="Ask your data" question="Ask in plain language about your own history.">
        <p className="text-sm">
          Choose a model and add its key first.{" "}
          <Link to="/settings" className="underline underline-offset-2">
            Open Settings
          </Link>
          .
        </p>
      </SectionCard>
    );
  }

  const send = (question: string) => {
    const q = question.trim();
    if (q === "" || ask.isPending) return;
    // Only the conversation itself is sent: what was asked and what was answered.
    const history: AssistantMessage[] = [
      ...turns.filter((t) => !t.error).map((t) => ({ role: t.role, content: t.content })),
      { role: "user", content: q },
    ];
    setTurns((t) => [...t, { role: "user", content: q }]);
    setText("");
    ask.mutate(history, {
      onSuccess: (a) =>
        setTurns((t) => [
          ...t,
          { role: "assistant", content: a.answer, looked: lookedAt(a.tools_used) },
        ]),
      onError: (e) =>
        setTurns((t) => [...t, { role: "assistant", content: e.message, error: true }]),
    });
  };

  return (
    <SectionCard
      title="Ask your data"
      question="Ask in plain language about your own history. It looks the numbers up; it does not guess them."
    >
      <div className="flex flex-col gap-4">
        {turns.length === 0 && (
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((e) => (
              <Button key={e} size="sm" variant="outline" onClick={() => send(e)}>
                {e}
              </Button>
            ))}
          </div>
        )}
        <ul className="flex flex-col gap-4" aria-live="polite">
          {turns.map((t, i) => (
            <li
              key={i}
              className={
                t.role === "user"
                  ? "bg-muted self-end rounded-2xl px-4 py-2.5 text-sm"
                  : t.error
                    ? "text-destructive bg-destructive/10 max-w-[95%] self-start rounded-2xl px-4 py-3 text-sm"
                    : "bg-card w-full max-w-[95%] self-start rounded-2xl border px-4 py-3 text-sm shadow-xs"
              }
            >
              {t.role === "user" || t.error ? (
                <p className="whitespace-pre-wrap">{t.content}</p>
              ) : (
                <AnswerText text={t.content} />
              )}
              {t.looked && <p className="text-muted-foreground mt-2 text-xs">{t.looked}</p>}
            </li>
          ))}
          {ask.isPending && <li className="text-muted-foreground text-sm">Looking at your data…</li>}
        </ul>
        <div ref={end} />
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(text);
              }
            }}
            rows={2}
            maxLength={4000}
            placeholder="Ask about your runs, weight, load, plan…"
            aria-label="Your question"
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" size="sm" disabled={text.trim() === "" || ask.isPending}>
              Ask
            </Button>
            {turns.length > 0 && (
              <Button type="button" size="sm" variant="ghost" onClick={() => setTurns([])}>
                New conversation
              </Button>
            )}
            {cfg && <span className="text-muted-foreground text-xs">{privacyLine(cfg)}</span>}
          </div>
        </form>
        <p className="text-muted-foreground text-xs">
          A cause is a hypothesis from your numbers, not a diagnosis, and this is not medical advice.
        </p>
      </div>
    </SectionCard>
  );
}
