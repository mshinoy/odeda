import { useParams } from "react-router-dom";
import { useActivity } from "@/api/queries/useActivity";
import { useWatches } from "@/api/queries/useWatches";
import { EmptyState } from "@/components/EmptyState";
import { ActivityHeader } from "@/features/activity/ActivityHeader";
import { ActivityPageSkeleton } from "@/features/activity/ActivityPageSkeleton";
import { EditActivityDialog } from "@/features/activity/edit/EditActivityDialog";
import { CompareRacesLink } from "@/features/compare/CompareRacesLink";
import { EnduranceActivity } from "@/features/activity/EnduranceActivity";
import { GymActivity } from "@/features/activity/gym/GymActivity";
import { shortWatch } from "@/features/health/watchName";
import { isGymSession } from "@/features/activity/gym/gymSession";

export function ActivityPage() {
  const { id = "" } = useParams();
  const { activity, isPending, error } = useActivity(id);
  const watches = useWatches().data;

  if (isPending) return <ActivityPageSkeleton />;
  if (error) return <EmptyState message={error.message} />;
  if (!activity) return <EmptyState message="Activity not found." />;

  return (
    <div className="flex flex-col gap-8">
      <ActivityHeader
        summary={activity.summary}
        edits={activity.edits}
        gear={activity.gear}
        route={activity.route}
        // Only worth saying once the history holds more than one watch.
        watch={
          activity.watch && (watches?.watches.length ?? 0) > 1
            ? (shortWatch(activity.watch.name) ?? "Earlier watch")
            : null
        }
        actions={
          <div className="flex items-center gap-2">
            {activity.summary.race && <CompareRacesLink summary={activity.summary} />}
            <EditActivityDialog activityId={activity.summary.id} />
          </div>
        }
      />
      {isGymSession(activity.summary) ? (
        <GymActivity activity={activity} />
      ) : (
        <EnduranceActivity activity={activity} />
      )}
    </div>
  );
}
