import { useEffect, useId, useState } from "react";

import { Alert, Button } from "@/components/ui";
import { errorMessage } from "@/lib/api";

import { insightsUrl, useUploadInsights } from "./api";

const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

export function InsightsUploader({
  profileId,
  hasExisting,
  onDone,
  submitLabel = "Upload screenshot",
}: {
  profileId: string;
  hasExisting: boolean;
  onDone?: () => void;
  submitLabel?: string;
}) {
  const id = useId();
  const upload = useUploadInsights();
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!file) return setPreview(null);
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function choose(f: File | undefined) {
    setError(null);
    if (!f) return setFile(null);
    if (!TYPES.includes(f.type)) return setError("Choose a JPEG, PNG or WebP image.");
    if (f.size > MAX_BYTES) return setError("That image is over 5 MB. Try a smaller screenshot.");
    setFile(f);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor={id} className="text-sm font-semibold">
            Insights screenshot
          </label>
          <input
            id={id}
            type="file"
            accept={TYPES.join(",")}
            className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-ink file:px-4 file:py-2 file:font-semibold file:text-cream hover:file:bg-forest"
            aria-describedby={`${id}-hint`}
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <p id={`${id}-hint`} className="mt-1.5 text-sm text-muted">
            A screenshot of your Insights → Audience screen. JPEG, PNG or WebP, up to 5 MB. Only you and the NextBanyan team can see it.
          </p>
        </div>
        {(preview || hasExisting) && (
          <figure className="overflow-hidden rounded-2xl border border-line bg-cream">
            <img
              src={preview ?? `${insightsUrl(profileId)}?v=${version}`}
              alt={preview ? "Preview of the selected screenshot" : "Your current insights screenshot"}
              className="max-h-72 w-full object-contain"
            />
            <figcaption className="px-3 py-2 text-xs text-muted">{preview ? "Selected file" : "Current screenshot"}</figcaption>
          </figure>
        )}
      </div>
      {(error || upload.isError) && <Alert tone="error">{error ?? errorMessage(upload.error)}</Alert>}
      <Button
        className="self-start"
        disabled={!file}
        loading={upload.isPending}
        onClick={() =>
          file &&
          upload.mutate(file, {
            onSuccess: () => {
              setFile(null);
              setVersion((v) => v + 1);
              onDone?.();
            },
          })
        }
      >
        {submitLabel}
      </Button>
    </div>
  );
}
