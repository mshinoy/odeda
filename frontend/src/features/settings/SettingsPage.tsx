import { useConfig } from "@/api/queries/useSettings";
import { BasicsPanel, PasswordPanel } from "@/features/settings/BasicsPanel";
import { AssistantPanel } from "@/features/settings/AssistantPanel";
import { AboutPanel } from "@/features/settings/AboutPanel";
import { BackupPanel } from "@/features/settings/BackupPanel";
import { EditsPanel } from "@/features/settings/EditsPanel";
import { GarminExportPanel } from "@/features/settings/GarminExportPanel";
import { FitbitPanel } from "@/features/settings/FitbitPanel";
import { GarminPanel } from "@/features/settings/GarminPanel";
import { PlanPanel } from "@/features/settings/PlanPanel";
import { RacePlacePanel } from "@/features/settings/RacePlacePanel";
import { SyncPanel } from "@/features/settings/SyncPanel";
import { ThemeToggle } from "@/features/settings/ThemeToggle";

/** Everything that is about the app rather than about a workout. */
export function SettingsPage() {
  const { data: config } = useConfig();
  if (config?.demo) return <DemoSettings />;
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <div className="flex flex-col gap-6">
        {/* First, because a new install has to get these right before anything is read. */}
        <BasicsPanel />
        <GarminPanel />
        {/* The way in that needs no sign-in: Garmin's own export ZIP. */}
        <GarminExportPanel />
        {/* The second source, beside the first: Garmin brings the training, Fitbit the scale. */}
        <FitbitPanel />
        {/* The third source. It brings no measurements, only what was meant to happen. */}
        <PlanPanel />
        {/* Beside the calendar: the race in it is where this place is read from. */}
        <RacePlacePanel />
      </div>
      <div className="flex flex-col gap-6">
        <SyncPanel />
        <AssistantPanel />
        <EditsPanel />
        <BackupPanel />
        <PasswordPanel />
        <ThemeToggle />
        <AboutPanel />
      </div>
    </div>
  );
}

/** On a read-only demo the cards that connect accounts, sync or change a password have
 * nothing to do, so they are left out and a note says why. What stays is what a visitor
 * can look at: the basics, the plan, the edits list, the theme and the version. */
function DemoSettings() {
  return (
    <div className="flex flex-col gap-6">
      <div role="note" className="bg-muted text-muted-foreground rounded-lg border p-4 text-sm">
        This is a read-only demo with synthetic data, so Settings is for looking at. On your own
        copy this is where you connect Garmin, set your heart rate and password, and subscribe to a
        training calendar.
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="flex flex-col gap-6">
          <BasicsPanel />
          <PlanPanel />
          <RacePlacePanel />
        </div>
        <div className="flex flex-col gap-6">
          <EditsPanel />
          <ThemeToggle />
          <AboutPanel />
        </div>
      </div>
    </div>
  );
}
