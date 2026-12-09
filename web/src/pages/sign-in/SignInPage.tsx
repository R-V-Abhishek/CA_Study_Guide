import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { api, meQuery, queryClient, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { loginHref, safeReturnTo } from "../../shell/returnTo";
import { Button, ButtonLink, ProblemMessage, Page } from "../../ui";

// Dev and test builds only; the production build folds this to false and drops the button.
const DEV_SIGN_IN = import.meta.env.MODE === "test" || import.meta.env.DEV;

function DevSignIn({ returnTo }: { returnTo: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const signIn = async () => {
    setBusy(true);
    setError(null);
    try {
      const me = await unwrap(
        api.POST("/api/auth/dev-login", { body: { subject: "dev|owner", display_name: "Owner" } }),
      );
      queryClient.setQueryData(keys.me(), me);
      await navigate(returnTo, { replace: true });
    } catch (caught) {
      setError(caught);
      setBusy(false);
    }
  };
  return (
    <>
      <Button variant="secondary" busy={busy} onClick={() => void signIn()}>
        Dev sign-in
      </Button>
      {error !== null && <ProblemMessage error={error} />}
    </>
  );
}

export default function SignInPage() {
  const [params] = useSearchParams();
  const returnTo = safeReturnTo(params.get("return_to"));
  const me = useQuery({ ...meQuery, retry: false });
  useEffect(() => {
    document.title = "Sign in — CA Final study";
  }, []);
  if (me.isSuccess) return <Navigate to={returnTo} replace />;
  return (
    <main className="sign-in">
      <Page title="Sign in" context="Use your Google account to open your study guide.">
        <ButtonLink href={loginHref(returnTo)}>Sign in with Google</ButtonLink>
        {DEV_SIGN_IN && <DevSignIn returnTo={returnTo} />}
      </Page>
    </main>
  );
}
