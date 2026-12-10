import { useEffect, useRef, useState } from "react";

import { Alert, Button, Dialog } from "@/components/ui";

/** Reads a QR code with the phone camera (jsQR, loaded only when needed). Cameras need HTTPS. */
export function QrScanner({ onResult, onClose }: { onResult: (text: string) => void; onClose: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const onResultRef = useRef(onResult);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    onResultRef.current = onResult;
  }, [onResult]);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let frame = 0;
    let stopped = false;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true });

    async function start() {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        setError("The camera only works over a secure (https) connection. Type the code instead.");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      } catch {
        setError("Couldn't open the camera. Allow camera access in your browser, or type the code.");
        return;
      }
      if (stopped || !videoRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const video = videoRef.current;
      video.srcObject = stream;
      await video.play().catch(() => undefined);
      const { default: jsQR } = await import("jsqr");
      const tick = () => {
        if (stopped) return;
        if (ctx && video.readyState === video.HAVE_ENOUGH_DATA && video.videoWidth) {
          const scale = Math.min(1, 480 / Math.max(video.videoWidth, video.videoHeight));
          canvas.width = Math.round(video.videoWidth * scale);
          canvas.height = Math.round(video.videoHeight * scale);
          ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
          const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
          const found = jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" });
          if (found?.data) {
            onResultRef.current(found.data);
            return;
          }
        }
        frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    }

    void start();
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  return (
    <Dialog open onClose={onClose} title="Scan the customer's QR code" footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {error ? (
        <Alert tone="warn">{error}</Alert>
      ) : (
        <div className="overflow-hidden rounded-2xl bg-ink">
          <video ref={videoRef} className="aspect-square w-full object-cover" muted playsInline aria-label="Camera preview" />
        </div>
      )}
    </Dialog>
  );
}
