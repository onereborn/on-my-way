import type { Metadata } from "next";
import Account from "./Account";

export const metadata: Metadata = { title: "Profile | OnMyWay" };

export default function Profile() {
  return (
    <main className="mx-auto w-full max-w-sm flex-1 px-4 py-10">
      <Account />
    </main>
  );
}
