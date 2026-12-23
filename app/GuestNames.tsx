import type { Guest } from "./requests";
import { answerNames } from "./useGuests";

// Who is going, who hasn't answered and who isn't going, with a line for each.
export default function GuestNames({ guests }: { guests: Guest[] }) {
  return (["accepted", "waiting", "declined"] as const).map((answer) => {
    const names = guests
      .filter((guest) => guest.answer === answer)
      .map((guest) => (guest.status === "you" ? "you" : guest.username));
    return (
      names.length > 0 && (
        <p key={answer} className="text-quiet">
          {answerNames[answer]}: {names.join(", ")}
        </p>
      )
    );
  });
}
