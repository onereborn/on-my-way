import ProfilePicture from "./ProfilePicture";
import type { Person } from "./requests";

// One person in a list: their picture and username, then any buttons.
export default function PersonRow({
  person,
  children,
}: {
  person: Person;
  children?: React.ReactNode;
}) {
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <ProfilePicture {...person} className="size-9 text-xl" />
      <span className="min-w-0 flex-1 break-words">{person.username}</span>
      {children}
    </li>
  );
}
