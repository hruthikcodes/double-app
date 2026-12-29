import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { Alert, ButtonLink, Card, Spinner, useToast } from "@/components/ui";
import { useInstagramLogin } from "@/features/influencer/api";
import { ConnectButton } from "@/features/influencer/InstagramConnect";
import { errorMessage } from "@/lib/api";

/** Where instagram.com sends people after they log in there, or cancel. */
export default function InstagramPage() {
  const [params] = useSearchParams();
  const login = useInstagramLogin(params.get("code"), params.get("state"));
  const navigate = useNavigate();
  const toast = useToast();
  const handle = login.data?.handle;

  useEffect(() => {
    if (!handle) return;
    toast.success(`@${handle} is connected. Your numbers now come from Instagram.`);
    void navigate("/app/profile", { replace: true });
  }, [handle, navigate, toast]);

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="mb-4 text-2xl font-extrabold">Connect Instagram</h1>
      <Card>
        <div className="flex flex-col gap-5" aria-live="polite">
          {login.isFetching || login.isSuccess ? (
            <p className="flex items-center gap-3 font-semibold">
              <Spinner /> Checking with Instagram…
            </p>
          ) : (
            <>
              {login.isError ? (
                <Alert tone="error">{errorMessage(login.error)}</Alert>
              ) : (
                <Alert tone="info" title="Instagram isn't connected">
                  The login wasn't finished, so nothing has changed.
                </Alert>
              )}
              <div className="flex flex-wrap gap-3">
                <ConnectButton label="Try again" />
                <ButtonLink to="/app/profile" variant="ghost">
                  Back to your profile
                </ButtonLink>
              </div>
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
