import type { Metadata } from "next";
import LoggedInOnly from "../LoggedInOnly";
import FreeTimes from "./FreeTimes";

export const metadata: Metadata = { title: "When are we all free? | OnMyWay" };

export default function Free() {
  return (
    <main className="mx-auto w-full max-w-xl flex-1 px-4 py-10">
      <LoggedInOnly>
        <h1 className="text-4xl">When are we all free?</h1>
        <FreeTimes />
      </LoggedInOnly>
    </main>
  );
}
