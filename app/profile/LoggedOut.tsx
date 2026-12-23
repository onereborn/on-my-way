"use client";

import Image from "next/image";
import { useState } from "react";
import Choices from "../Choices";
import { logIn, resetPassword, sendResetCode, signUp, type User } from "../requests";
import AccountForm, { CodeField, Field, NewPasswordField } from "./AccountForm";

type Step = "log in" | "sign up" | "forgot password" | "new password";

export default function LoggedOut({ onLoggedIn }: { onLoggedIn: (user: User) => void }) {
  const [step, setStep] = useState<Step>("log in");
  const [email, setEmail] = useState(""); // kept when moving between the forms

  const emailField = (
    <Field
      label="Email"
      name="email"
      type="email"
      autoComplete="email"
      maxLength={254}
      pattern="[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
      title="An email address, like sam@example.com"
      value={email}
      onChange={(change) => setEmail(change.target.value)}
    />
  );

  return (
    <>
      <Image
        src="/logo-stacked.svg"
        alt="OMW"
        width={343}
        height={598}
        loading="eager"
        className="mx-auto h-40 w-auto dark:invert"
      />
      <h1 className="sr-only">Profile</h1>

      {(step === "log in" || step === "sign up") && (
        <Choices
          label="Log in or sign up"
          options={[
            { value: "log in", label: "Log in" },
            { value: "sign up", label: "Sign up" },
          ]}
          value={step}
          onChange={setStep}
          className="mt-8 *:flex-1"
        />
      )}

      {step === "log in" && (
        <>
          <AccountForm
            key={step}
            button="Log in"
            onSend={async (read) =>
              onLoggedIn(await logIn({ email: read("email"), password: read("password") }))
            }
          >
            {emailField}
            <Field
              label="Password"
              name="password"
              type="password"
              autoComplete="current-password"
              maxLength={128}
            />
          </AccountForm>
          <button
            type="button"
            onClick={() => setStep("forgot password")}
            className="mt-4 block underline"
          >
            Forgot password?
          </button>
        </>
      )}

      {step === "sign up" && (
        <AccountForm
          key={step}
          button="Sign up"
          onSend={async (read) =>
            onLoggedIn(
              await signUp({
                email: read("email"),
                username: read("username"),
                password: read("password"),
              }),
            )
          }
        >
          {emailField}
          <Field
            label="Username"
            hint="3 to 20 letters, numbers or underscores"
            name="username"
            autoComplete="username"
            pattern="[A-Za-z0-9_]{3,20}"
            title="3 to 20 letters, numbers or underscores"
          />
          <NewPasswordField label="Password" />
        </AccountForm>
      )}

      {step === "forgot password" && (
        <>
          <h2 className="mt-8 text-2xl">Forgot password</h2>
          <p className="mt-1 text-quiet">We&apos;ll email you a code to choose a new one.</p>
          <AccountForm
            key={step}
            button="Send code"
            onSend={async (read) => {
              await sendResetCode(read("email"));
              setStep("new password");
            }}
          >
            {emailField}
          </AccountForm>
        </>
      )}

      {step === "new password" && (
        <>
          <h2 className="mt-8 text-2xl">Choose a new password</h2>
          {/* Never says whether the account exists, the same as the backend. */}
          <p className="mt-1 text-quiet">
            If {email} has an account, we&apos;ve emailed it a code. It works for 15 minutes.
          </p>
          <AccountForm
            key={step}
            button="Save password"
            onSend={async (read) =>
              onLoggedIn(
                await resetPassword({ email, code: read("code"), password: read("password") }),
              )
            }
          >
            <CodeField />
            <NewPasswordField label="New password" />
          </AccountForm>
        </>
      )}

      {(step === "forgot password" || step === "new password") && (
        <button type="button" onClick={() => setStep("log in")} className="mt-4 block underline">
          Back to log in
        </button>
      )}
    </>
  );
}
