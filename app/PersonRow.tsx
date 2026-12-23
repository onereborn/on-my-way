import Link from "next/link";
import ProfilePicture from "./ProfilePicture";
import type { Person } from "./requests";

// One person in a list: their picture and username, then any buttons. A friend's
// picture and username open their calendar.
export default function PersonRow({
  person,
  onOpen,
  children,
}: {
  person: Person;
  onOpen?: () => void; // runs when their calendar is opened
  children?: React.ReactNode;
}) {
  const name = (
    <>
      <ProfilePicture {...person} className="size-9 text-xl" />
      <span className="min-w-0 flex-1 break-words group-hover:underline">{person.username}</span>
    </>
  );
  const row = "flex min-w-0 flex-1 items-center gap-3";

  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2">
      {person.status === "friends" ? (
        <Link href={`/people/${person.username}`} onClick={onOpen} className={`group ${row}`}>
          {name}
        </Link>
      ) : (
        <div className={row}>{name}</div>
      )}
      {children}
    </li>
  );
}
