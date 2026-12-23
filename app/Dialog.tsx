"use client";

import { useEffect, useId, type RefObject } from "react";

// A window that pops up over the page. Close it with ref.current?.close().
export default function Dialog({
  ref,
  title,
  onClose,
  children,
}: {
  ref: RefObject<HTMLDialogElement | null>;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const titleId = useId();

  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, [ref]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      className="m-auto w-[calc(100%-2rem)] max-w-lg bg-paper p-4 text-ink backdrop:bg-black/50 sm:p-6"
    >
      <h2 id={titleId} className="text-2xl">
        {title}
      </h2>
      {children}
    </dialog>
  );
}
