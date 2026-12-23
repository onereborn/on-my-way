import type { Metadata } from "next";
import { Suspense } from "react";
import LoggedInOnly from "../../LoggedInOnly";
import FriendProfile from "./FriendProfile";

export const metadata: Metadata = { title: "Friend | OnMyWay" };

export default function FriendPage({ params }: PageProps<"/people/[username]">) {
  return (
    <main className="flex flex-1 flex-col">
      <LoggedInOnly>
        {/* The username is only known once someone opens the page. */}
        <Suspense>
          {params.then(({ username }) => (
            <FriendProfile username={username} />
          ))}
        </Suspense>
      </LoggedInOnly>
    </main>
  );
}
