import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";
import { queryClient } from "@/api/queryClient";
import { PreviewNote } from "@/components/PreviewNote";
import { TooltipProvider } from "@/components/ui/tooltip";
import { UnitsSync } from "@/features/settings/UnitsSync";
import { router } from "@/routes";
import { choicesSignature, useUnitsStore } from "@/store/units";

export function App() {
  // The formatters read the unit from a module, not from React, so a change has to
  // remount what they draw: the pages, charts and maps all rebuild their labels. The
  // query cache lives outside the key and is kept.
  const units = useUnitsStore((state) => choicesSignature(state.choices));
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={150}>
        <UnitsSync />
        <PreviewNote />
        {/* The public recap page holds a visitor's activities only in memory, so it must
            not be remounted; it reads the units itself. */}
        <RouterProvider
          key={window.location.pathname === "/wrapped" ? "wrapped" : units}
          router={router}
        />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
