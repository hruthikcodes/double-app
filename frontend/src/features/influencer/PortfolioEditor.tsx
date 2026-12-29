import { useId, useState } from "react";

import { Alert, Button, useToast } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import type { InfluencerProfile } from "@/lib/types";

import { portfolioUrl, useAddPortfolio, useRemovePortfolio } from "./api";

export const PORTFOLIO_MIN = 3;
export const PORTFOLIO_MAX = 8;
const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

/** A meme designer's samples. The NextBanyan team checks them before brands see any. */
export function PortfolioEditor({ profile }: { profile: InfluencerProfile }) {
  const id = useId();
  const add = useAddPortfolio();
  const remove = useRemovePortfolio();
  const toast = useToast();
  const [error, setError] = useState<string | null>(null);
  const count = profile.portfolio.length;
  const room = PORTFOLIO_MAX - count;
  const verified = profile.verification_status === "verified";
  const canRemove = !verified || count > PORTFOLIO_MIN;

  function upload(files: File[]) {
    setError(null);
    if (!files.length) return;
    if (files.some((f) => !TYPES.includes(f.type))) return setError("Choose JPEG, PNG or WebP images.");
    if (files.some((f) => f.size > MAX_BYTES)) return setError("Each image must be 5 MB or less.");
    if (files.length > room) return setError(`There's room for ${room} more. Choose fewer, or remove one first.`);
    add.mutate(files, {
      onSuccess: (p) =>
        toast.success(p.portfolio.length < PORTFOLIO_MIN ? `Added. ${PORTFOLIO_MIN - p.portfolio.length} more to go.` : "Added. The NextBanyan team checks new work, usually within a day."),
      onError: (err) => setError(errorMessage(err)),
    });
  }

  return (
    <div className="flex flex-col gap-4">
      {count > 0 && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {profile.portfolio.map((image, i) => (
            <li key={image.id} className="overflow-hidden rounded-2xl border border-line bg-cream">
              <img src={portfolioUrl(profile.id, image.id)} alt={`Your work, piece ${i + 1}`} className="aspect-square w-full object-cover" />
              <Button
                variant="ghost"
                size="sm"
                block
                disabled={!canRemove}
                aria-label={`Remove piece ${i + 1}`}
                loading={remove.isPending && remove.variables === image.id}
                onClick={() => remove.mutate(image.id, { onError: (err) => setError(errorMessage(err)) })}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
      {room > 0 && (
        <div>
          <label htmlFor={id} className="text-sm font-semibold">
            Add your work
          </label>
          <input
            id={id}
            type="file"
            multiple
            accept={TYPES.join(",")}
            disabled={add.isPending}
            className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-ink file:px-4 file:py-2 file:font-semibold file:text-cream hover:file:bg-forest disabled:opacity-60"
            aria-describedby={`${id}-hint`}
            onChange={(e) => {
              upload(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
          <p id={`${id}-hint`} className="mt-1.5 text-sm text-muted">
            {add.isPending ? "Uploading…" : `${count} of ${PORTFOLIO_MAX} pieces. Add at least ${PORTFOLIO_MIN}: JPEG, PNG or WebP, up to 5 MB each. Only show work you made yourself.`}
          </p>
        </div>
      )}
      {verified && (
        <p className="text-sm text-muted">Brands can see these. Adding a new piece sends your profile back for a quick check, and you keep at least {PORTFOLIO_MIN}.</p>
      )}
      {error && <Alert tone="error">{error}</Alert>}
    </div>
  );
}

/** The same work, for people looking at a designer. */
export function PortfolioGrid({ profileId, imageIds, handle, className }: { profileId: string; imageIds: string[]; handle: string; className?: string }) {
  return (
    <ul className={className ?? "grid grid-cols-2 gap-3 sm:grid-cols-3"}>
      {imageIds.map((imageId, i) => (
        <li key={imageId}>
          <a href={portfolioUrl(profileId, imageId)} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-2xl border border-line bg-cream">
            <img src={portfolioUrl(profileId, imageId)} alt={`Work by @${handle}, piece ${i + 1}`} loading="lazy" className="aspect-square w-full object-cover" />
          </a>
        </li>
      ))}
    </ul>
  );
}
