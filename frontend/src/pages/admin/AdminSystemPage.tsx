import type { ReactNode } from "react";

import { Alert, Badge, Button, Card, CardHeader, PageHeader, QueryState, Stat, useToast } from "@/components/ui";
import { ConnectionsCard } from "@/features/admin/ConnectionsCard";
import { useSystem } from "@/features/insights/api";
import { useRunVerification } from "@/features/redeem/api";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import type { SystemHealth } from "@/lib/types";

function formatBytes(bytes: number | null): string {
  if (bytes === null) return "—";
  const units = ["KB", "MB", "GB", "TB"];
  let size = bytes / 1024;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${size >= 10 ? Math.round(size) : size.toFixed(1)} ${units[unit]}`;
}

const JOB_DID: Record<string, [one: string, many: string]> = {
  verified: ["bill verified", "bills verified"],
  expired_codes: ["code expired", "codes expired"],
  launch_offers_expired: ["offer expired", "offers expired"],
  launch_bonuses_decided: ["bonus decided", "bonuses decided"],
  launch_reminders_sent: ["reminder sent", "reminders sent"],
  online_payments_found: ["online payment found", "online payments found"],
  instagram_accounts_read: ["Instagram account read", "Instagram accounts read"],
};

function whatItDid(result: Record<string, number>): string {
  const did = Object.entries(JOB_DID).filter(([key]) => result[key] > 0);
  if (did.length === 0) return "There was nothing to do.";
  return `${did.map(([key, [one, many]]) => `${formatNumber(result[key])} ${result[key] === 1 ? one : many}`).join(", ")}.`;
}

function JobCard({ job }: { job: SystemHealth["job"] }) {
  const run = useRunVerification();
  const toast = useToast();
  return (
    <Card>
      <CardHeader
        title="Hourly job"
        description="Verifies bills whose refund window has passed, ends old codes and offers, decides bonuses and checks online payments."
        action={
          <Button
            size="sm"
            variant="secondary"
            loading={run.isPending}
            onClick={() =>
              run.mutate(undefined, {
                onSuccess: (r) => toast.success(whatItDid(r)),
                onError: (err) => toast.error(errorMessage(err)),
              })
            }
          >
            Run now
          </Button>
        }
      />
      {job.started_at === null ? (
        <p className="text-sm text-muted">It hasn't run by itself yet.</p>
      ) : (
        <>
          <p>
            Last run <span className="font-bold">{formatDateTime(job.started_at)}</span>{" "}
            {job.error ? <Badge tone="coral">Failed</Badge> : job.finished_at ? <Badge tone="green">Worked</Badge> : <Badge tone="warn">Running</Badge>}
          </p>
          <p className="mt-1 break-words text-sm text-muted">{job.error ?? (job.finished_at && whatItDid(job.result))}</p>
        </>
      )}
    </Card>
  );
}

function BackupCard({ backup }: { backup: SystemHealth["backup"] }) {
  return (
    <Card>
      <CardHeader title="Backups" description="A copy of the database and all pictures, made every night and kept for 7 days on this server." />
      {backup === null ? (
        <Alert tone="info">The backup folder can't be read from here, so we can't tell if backups work.</Alert>
      ) : backup.last_at === null ? (
        <Alert tone="warn">There's no backup yet.</Alert>
      ) : (
        <>
          <p>
            Last one <span className="font-bold">{formatDateTime(backup.last_at)}</span>
          </p>
          <p className="mt-1 text-sm text-muted">
            {formatBytes(backup.size_bytes)} for the database · {formatNumber(backup.kept)} kept
          </p>
        </>
      )}
    </Card>
  );
}

const free = (bytes: number | null, total: number | null): { value: ReactNode; hint?: string } =>
  bytes === null ? { value: "—" } : { value: formatBytes(bytes), hint: `of ${formatBytes(total)}` };

export default function AdminSystemPage() {
  const system = useSystem();
  return (
    <>
      <PageHeader
        title="System"
        description="Whether the server, its backups and its connections work."
        action={
          <Button variant="secondary" loading={system.isFetching} onClick={() => void system.refetch()}>
            Check again
          </Button>
        }
      />
      <QueryState query={system}>
        {(s) => (
          <div className="flex flex-col gap-5">
            {s.problems.length === 0 ? (
              <Alert tone="success">No problems found.</Alert>
            ) : (
              s.problems.map((problem) => (
                <Alert key={problem} tone="warn">
                  {problem}
                </Alert>
              ))
            )}
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <JobCard job={s.job} />
              <BackupCard backup={s.backup} />
            </div>
            <Card>
              <CardHeader title="Server" description={`Running since ${formatDateTime(s.running_since)}.`} />
              <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Free disk space" {...free(s.disk_free_bytes, s.disk_total_bytes)} />
                <Stat label="Free memory" {...free(s.memory_free_bytes, s.memory_total_bytes)} />
                <Stat label="Database" value={formatBytes(s.database_bytes)} />
                <Stat label="Pictures" value={formatNumber(s.uploads)} />
              </dl>
            </Card>
            <ConnectionsCard />
          </div>
        )}
      </QueryState>
    </>
  );
}
