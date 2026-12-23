"use client";

import { useRouter } from "next/navigation";
import { Fragment, useEffect } from "react";
import { useAccount } from "./account";
import { usePlan } from "./PlanProvider";

// Sends anyone who is logged out to the log in page.
export default function LoggedInOnly({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const loggedOut = useAccount() === null;
  const { visit } = usePlan();

  // Not redirect(), as Next.js keeps this page running while another one is
  // open, and it would send them away again after they had logged in.
  useEffect(() => {
    if (loggedOut) router.replace("/profile");
  }, [loggedOut, router]);

  // Next.js also keeps whatever was typed on this page. The new key clears it, so
  // the next person to log in doesn't see it.
  return loggedOut ? null : <Fragment key={visit}>{children}</Fragment>;
}
