import { Button, useToast } from "@/components/ui";
import { useCloseAccount, useMe } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";
import { formatTime } from "@/lib/format";

/** On every page while an admin has someone's account open: whose it is, and the way back. */
export function OpenedBanner() {
  const me = useMe().data;
  const close = useCloseAccount();
  const toast = useToast();
  if (!me?.opened_by) return null;
  return (
    <div role="status" className="flex items-center justify-between gap-3 bg-ink px-4 py-2 text-sm text-cream md:px-8 print:hidden">
      <p className="min-w-0">
        You're in <strong className="break-words text-lime">{me.user.full_name}</strong>'s account until {formatTime(me.opened_by.until)}.{" "}
        <span className="hidden sm:inline">What you do here is recorded under your name.</span>
      </p>
      <Button
        size="sm"
        variant="accent"
        className="shrink-0"
        loading={close.isPending || close.isSuccess}
        onClick={() => close.mutate(undefined, { onError: (e) => toast.error(errorMessage(e)) })}
      >
        Back to admin
      </Button>
    </div>
  );
}
