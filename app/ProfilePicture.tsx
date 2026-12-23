import type { Picture } from "./requests";

// Someone's picture: an emoji on a round background. Set its size with className.
export default function ProfilePicture({
  picture,
  className,
}: {
  picture: Picture;
  className: string;
}) {
  return (
    <span
      aria-hidden="true"
      style={{ backgroundColor: picture.colour }}
      className={`flex shrink-0 items-center justify-center rounded-full leading-none ${className}`}
    >
      {picture.emoji}
    </span>
  );
}
