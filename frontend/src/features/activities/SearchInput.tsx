import { Search } from "lucide-react";
import { cn } from "cn";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import { useDebouncedCallback } from "@/hooks/useDebouncedCallback";

// Long enough to skip the requests for a word being typed, short enough to feel live.
const SEARCH_DEBOUNCE_MS = 250;

interface SearchInputProps {
  /** The search in the URL. */
  value: string;
  /** Called with the trimmed text once typing pauses. */
  onCommit: (q: string) => void;
  /** Sizing for the box around it; a fixed width by default. */
  className?: string;
}

export function SearchInput({ value, onCommit, className }: SearchInputProps) {
  const [text, setText] = useState(value);
  const [seenValue, setSeenValue] = useState(value);
  const commit = useDebouncedCallback(onCommit, SEARCH_DEBOUNCE_MS);

  // The URL moved on its own (Back, "Clear filters"): show its search. Our own commits
  // arrive trimmed, so compare trimmed, or a trailing space would be eaten mid-typing.
  if (value !== seenValue) {
    setSeenValue(value);
    if (value !== text.trim()) setText(value);
  }

  return (
    <div className={cn("relative", className)}>
      <Search
        className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2"
        aria-hidden
      />
      <Input
        type="search"
        aria-label="Search names"
        placeholder="Search"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          commit(event.target.value.trim());
        }}
        className="w-full pl-8"
      />
    </div>
  );
}
