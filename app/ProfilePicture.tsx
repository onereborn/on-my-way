import type { Picture } from "./requests";

// Someone's picture: an emoji on a round background, or the first letter of their
// username if they haven't chosen one. Set its size with className.
export default function ProfilePicture({
  picture,
  username = "",
  className,
}: {
  picture: Picture | null;
  username?: string;
  className: string;
}) {
  return (
    <span
      aria-hidden="true"
      style={{ backgroundColor: picture?.colour }}
      className={`flex shrink-0 items-center justify-center rounded-full bg-neutral-200 leading-none ${className}`}
    >
      {picture?.emoji ?? username.charAt(0).toUpperCase()}
    </span>
  );
}
