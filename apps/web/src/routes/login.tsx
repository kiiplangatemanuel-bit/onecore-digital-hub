import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import {
  ApiError,
  api,
  describeApiError,
  isApiConfigured,
  setActiveOrganizationId,
  type LoginAudience,
} from "@/lib/api";
import { loginSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/login")({
  head: () =>
    pageHead({ title: "Log in", description: "Client access and project enquiries for OneCore services.", path: "/login" }),
  component: Login,
});

function Login() {
  return (
    <AuthShell
      title="Client access is arranged by OneCore"
      subtitle="OneCore Digital Hub is the private workspace for OneCore staff. Client solutions are delivered through their own applications, with access details provided by the OneCore delivery team."
      footer={<>Planning a project? <Link to="/support" className="font-medium text-primary hover:underline">Contact OneCore or request a quotation</Link>.</>}
    >
      <p className="text-sm text-muted-foreground">
        There are no client or organisation accounts in this portal. For assistance with an active
        client solution, contact your OneCore account or delivery contact.
      </p>
    </AuthShell>
  );
}

export function LoginForm({
  adminMode = false,
  superadminMode = false,
  staffMode = false,
  developerMode = false,
  applicantMode = false,
  partnerMode = false,
  clientMode = false,
}: {
  adminMode?: boolean;
  superadminMode?: boolean;
  staffMode?: boolean;
  developerMode?: boolean;
  applicantMode?: boolean;
  partnerMode?: boolean;
  clientMode?: boolean;
}) {
  const configured = isApiConfigured();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [studentMode, setStudentMode] = useState(false);
  const [institutionSlug, setInstitutionSlug] = useState("");
  const [studentNumber, setStudentNumber] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [passwordChangeMessage, setPasswordChangeMessage] = useState("");
  const [code, setCode] = useState("");
  const [accessMessage, setAccessMessage] = useState("");
  const [loginStatus, setLoginStatus] = useState("");
  const [developerOrg, setDeveloperOrg] = useState("");
  const challengeSubmitted = useRef(false);

  // Clean credentials left in the URL by an older deployed login bundle or
  // accidental native GET submission. Preserve unrelated query parameters.
  useEffect(() => {
    const url = new URL(window.location.href);
    const hasCredentials = ["email", "password", "username"].some((key) =>
      url.searchParams.has(key),
    );
    if (hasCredentials) {
      for (const key of ["email", "password", "username"]) url.searchParams.delete(key);
      window.history.replaceState(
        window.history.state,
        "",
        `${url.pathname}${url.search}${url.hash}`,
      );
    }
  }, []);
  const login = useMutation({
    mutationFn: (credentials: {
      email: string;
      password: string;
      audience?: LoginAudience;
      onStatus?: (message: string) => void;
    }) => api.login(credentials),
    onSuccess: () => {
      setLoginStatus("");
      queryClient.removeQueries({ queryKey: ["login-account-profile"] });
      queryClient.removeQueries({ queryKey: ["current-user"] });
      queryClient.removeQueries({ queryKey: ["organizations"] });
      queryClient.removeQueries({ queryKey: ["workspace-access"] });
      queryClient.removeQueries({ queryKey: ["workspace-dashboard"] });
      queryClient.removeQueries({ queryKey: ["developer-login-organizations"] });
      queryClient.removeQueries({ queryKey: ["developer-login-access"] });
    },
  });
  const passwordChange = useMutation({
    mutationFn: api.changeStudentTemporaryPassword,
    onSuccess: () => {
      login.reset();
      setPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      setPasswordChangeMessage("Password updated. Sign in with your institution and registration number.");
    },
  });
  const challenge = useMutation({
    mutationFn: ({ token, value }: { token: string; value: string }) =>
      api.completeMfaChallenge(token, value),
    onSuccess: () => {
      // The profile and audience checks below choose the correct destination.
    },
    onError: (error) => {
      challengeSubmitted.current = false;
      setCode("");
      // A consumed/expired challenge cannot be retried. Return to password sign-in
      // so the next attempt receives a fresh server-issued challenge.
      if (error instanceof ApiError && error.status === 401) {
        api.logout();
        login.reset();
      }
    },
  });

  // Authentication is intentionally button/keyboard-driven, never native-form-driven.
  // Do not use a native HTML form for authentication. Some browsers submit a
  // form before the client router hydrates, causing a full-page refresh and
  // discarding the in-flight login. Explicit button and Enter handlers keep
  // password and MFA submission inside this React flow only.
  const submitCredentials = () => {
    if (studentMode) {
      if (!institutionSlug.trim() || !studentNumber.trim() || !password) {
        setErrors({
          institutionSlug: !institutionSlug.trim() ? "Enter your institution slug." : "",
          studentNumber: !studentNumber.trim() ? "Enter your registration number." : "",
          password: !password ? "Enter your password." : "",
        });
        return;
      }
      setErrors({});
      setAccessMessage("");
      setPasswordChangeMessage("");
      setLoginStatus("Connecting to your institution…");
      challengeSubmitted.current = false;
      challenge.reset();
      login.mutate({
        email: `student:${institutionSlug.trim()}:${studentNumber.trim()}`,
        password,
        audience: "customer",
        onStatus: setLoginStatus,
      });
      return;
    }
    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      setErrors(fieldErrors(parsed.error.issues));
      return;
    }
    setErrors({});
    setAccessMessage("");
    setLoginStatus("Connecting to OneCore…");
    challengeSubmitted.current = false;
    challenge.reset();
    login.mutate({
      ...parsed.data,
      audience: adminMode || superadminMode || staffMode ? "admin" : developerMode ? "developer" : "customer",
      onStatus: setLoginStatus,
    });
  };
  const submitPasswordChange = () => {
    const newPasswordHasLetter = /[A-Za-z]/.test(newPassword);
    const newPasswordHasNumber = /\d/.test(newPassword);
    if (newPassword.length < 12 || !newPasswordHasLetter || !newPasswordHasNumber) {
      setAccessMessage("Choose a password with at least 12 characters, including a letter and a number.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setAccessMessage("The new passwords do not match.");
      return;
    }
    setAccessMessage("");
    setPasswordChangeMessage("");
    passwordChange.mutate({
      institution_slug: institutionSlug.trim(),
      student_number: studentNumber.trim(),
      temporary_password: password,
      new_password: newPassword,
    });
  };
  const handleCredentialKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      if (!login.isPending) submitCredentials();
    }
  };
  const submitMfa = () => {
    const token = login.data?.challenge_token;
    if (challengeSubmitted.current || challenge.isPending) return;
    if (typeof token === "string" && code.trim()) {
      challengeSubmitted.current = true;
      challenge.mutate({ token, value: code.trim() });
    }
  };
  const handleMfaKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      submitMfa();
    }
  };
  const signedIn =
    !!challenge.data?.access_token ||
    (!!login.data?.access_token && !login.data.mfa_required && !login.data.mfa_enrollment_required);
  const profile = useQuery({
    queryKey: ["login-account-profile"],
    queryFn: api.me,
    enabled: signedIn,
    retry: false,
  });
  const role = profile.data?.platform_role ?? "";
  // Only the authenticated platform role controls administrator routing.
  // Email identity is not an authorization attribute.
  const privilegedRoles = [
    "root_superadmin",
    "platform_admin",
    "security_admin",
    "cms_admin",
    "support_admin",
    "developer_api_admin",
    "maintenance_admin",
    "incident_commander",
    "release_manager",
    "analytics_admin",
    "recruitment_admin",
    "product_developer",
    "client_delivery_manager",
    "ceo",
  ];
  const privileged = privilegedRoles.includes(role);
  const canOpenAdmin = superadminMode
    ? role === "root_superadmin"
    : staffMode
      ? privileged && role !== "root_superadmin"
      : privileged;
  const adminDestination = role === "root_superadmin" ? "/superadmin" : "/admin";
  const developerOrganizations = useQuery({
    queryKey: ["developer-login-organizations"],
    queryFn: api.organizations,
    enabled: developerMode && signedIn && profile.isSuccess && !privileged,
    retry: false,
  });
  useEffect(() => {
    if (!developerOrganizations.data?.length) return;
    const id = String(developerOrganizations.data[0].id);
    setDeveloperOrg(id);
    setActiveOrganizationId(id);
  }, [developerOrganizations.data]);
  const developerAccess = useQuery({
    queryKey: ["developer-login-access", developerOrg],
    queryFn: api.workspaceAccess,
    enabled: developerMode && signedIn && !!developerOrg,
    retry: false,
  });
  const developerAllowed = developerAccess.data?.modules.includes("developer") === true;
  useEffect(() => {
    if (!signedIn || profile.isPending || profile.isError || !profile.data) return;
    if (superadminMode) {
      if (role === "root_superadmin") void navigate({ to: "/superadmin" });
      else {
        api.logout();
        setAccessMessage("This account is not the authorized OneCore root Superadmin account.");
      }
      return;
    }
    if (staffMode) {
      if (privileged && role !== "root_superadmin") {
        const requested = new URLSearchParams(window.location.search).get("next");
        const destination = role === "ceo" ? "/ceo" : requested === "/staffs" ? "/staffs" : "/staffs/messages";
        window.location.assign(destination);
      } else {
        api.logout();
        setAccessMessage("This account does not have an authorized OneCore staff administration role.");
      }
      return;
    }
    if (adminMode) {
      if (canOpenAdmin) {
        const requested = new URLSearchParams(window.location.search).get("next");
        const safe = requested && requested.startsWith("/admin/") && !requested.startsWith("//") ? requested : adminDestination;
        window.location.assign(safe);
      }
      else {
        api.logout();
        setAccessMessage("This account does not have an authorized platform administrator role.");
      }
      return;
    }
    if (privileged) {
      api.logout();
      setAccessMessage(
        role === "root_superadmin"
          ? "OneCore Superadmin accounts must use /admin/login."
          : "OneCore staff accounts must use /staffs/login.",
      );
      return;
    }
    if (applicantMode) {
      window.location.assign("/careers/portal");
      return;
    }
    if (partnerMode) {
      window.location.assign("/partners/portal");
      return;
    }
    if (developerMode) {
      if (developerOrganizations.isPending || developerAccess.isPending) return;
      if (developerAllowed) window.location.assign("/developers/portal");
      else {
        setAccessMessage(
          "Your developer account is verified and signed in. Developer API access is pending approval; your account remains active. Contact OneCore to request the Developer module.",
        );
      }
      return;
    }
    const requestedNext = new URLSearchParams(window.location.search).get("next");
    const safeNext =
      requestedNext && requestedNext.startsWith("/") && !requestedNext.startsWith("//")
        ? requestedNext
        : clientMode ? "/client/portal" : "/app";
    if (safeNext === "/app") void navigate({ to: "/app" });
    else window.location.assign(safeNext);
  }, [
    signedIn,
    profile.isPending,
    profile.isError,
    profile.data,
    adminMode,
    superadminMode,
    staffMode,
    developerMode,
    applicantMode,
    partnerMode,
    canOpenAdmin,
    adminDestination,
    privileged,
    developerOrganizations.isPending,
    developerAccess.isPending,
    developerAllowed,
    navigate,
  ]);

  return (
    <AuthShell
      showPoweredBy={!staffMode && !superadminMode && !adminMode}
      title={
        superadminMode
          ? "OneCore Superadmin sign in"
          : staffMode
            ? "OneCore Staff sign in"
            : adminMode
              ? "Administrator sign in"
          : developerMode
            ? "Developer sign in"
            : applicantMode
              ? "Applicant sign in"
              : partnerMode
                ? "Partner sign in"
                : clientMode
                  ? "Client project sign in"
                  : "Customer sign in"
      }
      subtitle={
        superadminMode
          ? "Restricted access for the OneCore root Superadmin account."
          : staffMode
            ? "Authorized OneCore staff can access internal operations and support tools."
            : adminMode
              ? "Use your privileged account to access platform administration."
          : developerMode
            ? "Sign in to the developer console. Your organization must have Developer API access enabled."
            : applicantMode
              ? "Sign in to manage your OneCore job applications."
              : partnerMode
                ? "Sign in to access your OneCore partner account."
                : clientMode
                  ? "Sign in to view approved progress on your OneCore project."
                  : "Access your organisation workspace."
      }
      footer={
        superadminMode || staffMode || adminMode ? (
          <>OneCore internal access · Authorized accounts only.</>
        ) : developerMode ? (
          <>
            New developer?{" "}
            <a href="/developers/register" className="font-medium text-primary hover:underline">
              Create a developer account
            </a>
          </>
        ) : applicantMode ? (
          <>
            New applicant?{" "}
            <a href="/careers/register" className="font-medium text-primary hover:underline">
              Create an applicant account
            </a>
          </>
        ) : partnerMode ? (
          <>
            New partner?{" "}
            <a href="/partners/register" className="font-medium text-primary hover:underline">
              Apply for a partner account
            </a>
          </>
        ) : (
          <>Your organisation administrator manages account access. Contact your organisation if you need a login.</>
        )
      }
    >
      {!configured && <ApiPendingNotice feature="Sign-in" />}
      {accessMessage && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
        >
          {accessMessage}
        </div>
      )}
      {(login.isError || challenge.isError || passwordChange.isError) && (
        <div
          role="alert"
          className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          {describeApiError(login.error ?? challenge.error ?? passwordChange.error)}
        </div>
      )}
      {passwordChangeMessage && (
        <div role="status" className="mb-4 rounded-lg border border-success/40 bg-success/10 p-3 text-sm">
          {passwordChangeMessage}
        </div>
      )}
      {login.data?.password_change_required ? (
        <div role="form" aria-label="Change temporary student password" className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Your institution issued a temporary password. Set a private password before continuing.
          </p>
          <Field
            id="student-new-password"
            label="New password"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                submitPasswordChange();
              }
            }}
          />
          <Field
            id="student-confirm-password"
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            value={confirmNewPassword}
            onChange={(event) => setConfirmNewPassword(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                submitPasswordChange();
              }
            }}
          />
          <Button
            type="button"
            className="w-full"
            onClick={submitPasswordChange}
            disabled={passwordChange.isPending}
          >
            {passwordChange.isPending ? "Updating password…" : "Change password"}
          </Button>
        </div>
      ) : login.data?.mfa_required && !signedIn && typeof login.data.challenge_token === "string" ? (
        <div role="form" aria-label="Multi-factor authentication" className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Enter the six-digit code from your authenticator app, or use a recovery code.
          </p>
          <Field
            id="mfa-code"
            label="Authenticator or recovery code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            onKeyDown={handleMfaKeyDown}
            autoComplete="one-time-code"
          />
          <Button
            type="button"
            className="w-full"
            onClick={submitMfa}
            disabled={challenge.isPending || !code.trim()}
          >
            {challenge.isPending ? "Verifying…" : "Verify and continue"}
          </Button>
        </div>
      ) : login.data?.mfa_enrollment_required ? (
        <div role="status" className="rounded-lg border p-4 text-sm">
          Privileged accounts must enrol in multi-factor authentication before accessing OneCore.
          <Link to="/mfa-setup" className="mt-3 block font-semibold text-primary underline">
            Set up MFA →
          </Link>
        </div>
      ) : signedIn ? (
        <div
          role="status"
          className="rounded-lg border border-success/40 bg-success/10 p-4 text-sm"
        >
          Signed in successfully. Your secure session is ready.
          {profile.isPending ? (
            <p className="mt-3 text-muted-foreground">
              Checking your account and organization access…
            </p>
          ) : profile.isError ? (
            <div className="mt-3 space-y-2">
              <p className="text-destructive">{describeApiError(profile.error)}</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void profile.refetch()}
                disabled={profile.isFetching}
              >
                {profile.isFetching ? "Retrying account check…" : "Retry account check"}
              </Button>
            </div>
          ) : adminMode || superadminMode || staffMode || developerMode ? (
            (adminMode || superadminMode || staffMode) && canOpenAdmin ? (
              <a
                href={adminDestination}
                className="mt-3 block font-semibold text-primary underline"
              >
                Continue to authorized platform workspace →
              </a>
            ) : developerMode && developerAccess.isPending ? (
              <p className="mt-3 text-muted-foreground">Checking developer access…</p>
            ) : developerMode && developerAllowed ? (
              <a href="/app/developer" className="mt-3 block font-semibold text-primary underline">
                Open developer console →
              </a>
            ) : (
              <p className="mt-3 text-muted-foreground">
                {accessMessage || "This account is not authorized for this sign-in area."}
              </p>
            )
          ) : (
            <p className="mt-3 text-muted-foreground">Opening your workspace…</p>
          )}
        </div>
      ) : (
        <div
          role="form"
          aria-label={superadminMode ? "OneCore Superadmin sign in" : staffMode ? "OneCore Staff sign in" : adminMode ? "Administrator sign in" : studentMode ? "Student sign in" : "Customer sign in"}
          aria-busy={login.isPending}
          className="space-y-4"
        >
          {!adminMode && !superadminMode && !staffMode && !developerMode && !applicantMode && !partnerMode && !clientMode && (
            <Button
              type="button"
              variant="outline"
              className="w-full"
              aria-pressed={studentMode}
              onClick={() => {
                setStudentMode((current) => !current);
                setErrors({});
                setAccessMessage("");
                login.reset();
              }}
            >
              {studentMode ? "Use work email instead" : "University or college student sign in"}
            </Button>
          )}
          {studentMode ? (
            <>
              <Field
                id="institution-slug"
                label="Institution slug"
                autoComplete="organization"
                value={institutionSlug}
                onChange={(event) => setInstitutionSlug(event.target.value)}
                onKeyDown={handleCredentialKeyDown}
                error={errors["institutionSlug"]}
              />
              <Field
                id="student-number"
                label="Registration number"
                autoComplete="username"
                value={studentNumber}
                onChange={(event) => setStudentNumber(event.target.value)}
                onKeyDown={handleCredentialKeyDown}
                error={errors["studentNumber"]}
              />
            </>
          ) : (
            <Field
              id="email"
              label="Work email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              onKeyDown={handleCredentialKeyDown}
              error={errors["email"]}
            />
          )}
          <Field
            id="password"
            label={studentMode ? "Password or temporary password" : "Password"}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            onKeyDown={handleCredentialKeyDown}
            error={errors["password"]}
          />
          {studentMode ? (
            <p className="text-right text-sm text-muted-foreground">
              Forgot your password? Contact your institution registrar.
            </p>
          ) : (
            <p className="text-right text-sm">
              <a href="/forgot-password" className="text-primary hover:underline">
                Forgot password?
              </a>
            </p>
          )}
          <Button
            type="button"
            variant="hero"
            size="lg"
            className="w-full"
            onClick={submitCredentials}
            disabled={!configured || login.isPending}
          >
            {login.isPending ? loginStatus || "Signing in…" : "Log in"}
          </Button>
          <p className="text-center text-sm">
            <Link to="/support" className="text-muted-foreground hover:text-foreground">
              Trouble signing in? Contact support
            </Link>
          </p>
          {!adminMode && !superadminMode && !staffMode && !developerMode && !applicantMode && !partnerMode && !clientMode && (
            <p className="text-center text-xs text-muted-foreground">
              <a href="/developers/login" className="underline">
                Developer sign in
              </a>{" "}
              ·{" "}
              <a href="/careers/login" className="underline">
                Job applicant sign in
              </a>
            </p>
          )}
          {applicantMode && (
            <p className="text-center text-xs text-muted-foreground">
              <a href="/careers/register" className="underline">
                Create applicant account
              </a>
            </p>
          )}
          {partnerMode && (
            <p className="text-center text-xs text-muted-foreground">
              <a href="/partners/register" className="underline">
                Apply for partner account
              </a>
            </p>
          )}
          {developerMode && (
            <p className="text-center text-xs text-muted-foreground">
              <a href="/developers/register" className="underline">
                Create developer account
              </a>
            </p>
          )}
        </div>
      )}
    </AuthShell>
  );
}
