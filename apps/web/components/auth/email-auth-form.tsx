"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { type AuthEmailInput, authEmailSchema } from "@movindesk/shared";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldSeparator,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { emailAuthUrl, socialAuthUrl } from "@/lib/kinde/urls";
import { routes } from "@/lib/routes";
import { AuthHeading, SubmitButton } from "./auth-ui";
import { GoogleButton } from "./google-button";

const copy = {
  "sign-in": {
    title: "Welcome back",
    subhead: "Sign in to your MovinDesk account.",
    submitLabel: "Sign in",
    hint: "We'll email you a 6-digit code. No password needed.",
    switchText: "Don't have an account?",
    switchLabel: "Sign up",
    switchHref: routes.signUp,
  },
  "sign-up": {
    title: "Create your account",
    subhead: "Set up MovinDesk for your business in a few minutes.",
    submitLabel: "Sign up",
    hint: "Joining a team? Use the email you were invited with.",
    switchText: "Already have an account?",
    switchLabel: "Sign in",
    switchHref: routes.signIn,
  },
} as const;

export function EmailAuthForm({
  mode,
  emailConnectionId,
  googleConnectionId,
  returnTo,
}: {
  mode: keyof typeof copy;
  emailConnectionId: string | null;
  /** Hides the Google button when the connection isn't set up. */
  googleConnectionId: string | null;
  returnTo: string;
}) {
  const text = copy[mode];
  const [leaving, setLeaving] = useState<"email" | "google" | null>(null);
  const form = useForm<AuthEmailInput>({
    resolver: zodResolver(authEmailSchema),
    defaultValues: { email: "" },
  });
  const { errors } = form.formState;

  // Going back from Kinde can restore this page as it was left, still pending.
  useEffect(() => {
    const reset = () => setLeaving(null);
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);

  const onSubmit = form.handleSubmit(({ email }) => {
    setLeaving("email");
    window.location.assign(
      emailAuthUrl({
        email,
        connectionId: emailConnectionId,
        returnTo,
      }),
    );
  });

  function continueWithGoogle(connectionId: string) {
    setLeaving("google");
    window.location.assign(socialAuthUrl({ connectionId, returnTo }));
  }

  return (
    <form className="flex flex-col gap-6" onSubmit={onSubmit} noValidate>
      <FieldGroup>
        <AuthHeading title={text.title}>{text.subhead}</AuthHeading>
        <Field data-invalid={!!errors.email}>
          <FieldLabel htmlFor="email">Email</FieldLabel>
          <Input
            variant="ink"
            id="email"
            type="email"
            autoComplete="email"
            autoFocus
            placeholder="you@yourbusiness.com"
            disabled={leaving !== null}
            aria-invalid={!!errors.email}
            aria-describedby={errors.email ? undefined : "email-hint"}
            {...form.register("email")}
          />
          {errors.email ? (
            <FieldError errors={[errors.email]} />
          ) : (
            <FieldDescription id="email-hint">{text.hint}</FieldDescription>
          )}
        </Field>
        <Field>
          <SubmitButton
            pending={leaving === "email"}
            disabled={leaving !== null}
          >
            {text.submitLabel}
          </SubmitButton>
        </Field>
        {googleConnectionId ? (
          <>
            <FieldSeparator>Or continue with</FieldSeparator>
            <Field>
              <GoogleButton
                pending={leaving === "google"}
                disabled={leaving !== null}
                onClick={() => continueWithGoogle(googleConnectionId)}
              />
            </Field>
          </>
        ) : null}
        <FieldDescription className="text-center">
          {text.switchText}{" "}
          <Link
            href={
              returnTo === routes.dashboard
                ? text.switchHref
                : `${text.switchHref}?${new URLSearchParams({ post_login_redirect_url: returnTo })}`
            }
          >
            {text.switchLabel}
          </Link>
        </FieldDescription>
      </FieldGroup>
    </form>
  );
}
