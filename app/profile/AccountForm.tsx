"use client";

import { useState } from "react";
import { errorMessage } from "../requests";

// A form with one button that shows Python's message if something is wrong.
export default function AccountForm({
  button,
  onSend,
  children,
}: {
  button: string;
  onSend: (read: (name: string) => string) => Promise<void>; // reads a box by its name
  children: React.ReactNode;
}) {
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();

  async function send(form: HTMLFormElement) {
    const data = new FormData(form);
    setSending(true);
    setError(undefined);
    try {
      await onSend((name) => String(data.get(name)));
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSending(false);
    }
  }

  return (
    <form
      className="mt-6 space-y-4"
      onSubmit={(submit) => {
        submit.preventDefault();
        if (!sending) send(submit.currentTarget);
      }}
    >
      {children}
      {error && <p role="alert">{error}</p>}
      <button className="h-12 w-full bg-ink text-white">
        {sending ? "One moment..." : button}
      </button>
    </form>
  );
}

export function Field({
  label,
  hint,
  ...input
}: { label: string; hint?: string } & React.ComponentProps<"input">) {
  return (
    <label className="block">
      {label}
      <input required className="block h-11 w-full border border-neutral-400 px-2" {...input} />
      {hint && <span className="text-sm text-quiet">{hint}</span>}
    </label>
  );
}

// The rules here match the backend's, so mistakes are caught before sending.
export function NewPasswordField({ label }: { label: string }) {
  return (
    <Field
      label={label}
      hint="At least 8 characters"
      name="password"
      type="password"
      autoComplete="new-password"
      minLength={8}
      maxLength={128}
    />
  );
}

export function CodeField() {
  return (
    <Field
      label="6-digit code"
      name="code"
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern="\s*[0-9]{6}\s*"
      title="The 6 numbers from the email"
    />
  );
}
