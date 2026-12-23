"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAccount } from "./account";

// Sends anyone who is logged out to the log in page.
export default function LoggedInOnly({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const loggedOut = useAccount() === null;

  // Not redirect(), as Next.js keeps this page running while another one is
  // open, and it would send them away again after they had logged in.
  useEffect(() => {
    if (loggedOut) router.replace("/profile");
  }, [loggedOut, router]);

  return loggedOut ? null : children;
}
