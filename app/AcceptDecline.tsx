// The two buttons that answer a friend request or an invite.
export default function AcceptDecline({
  name,
  onAccept,
  onDecline,
}: {
  name: string; // what they answer, for screen readers
  onAccept: () => void;
  onDecline: () => void;
}) {
  return (
    <div className="grid basis-full grid-cols-2 gap-2">
      <button
        type="button"
        aria-label={`Accept ${name}`}
        onClick={onAccept}
        className="h-11 bg-ink text-paper"
      >
        Accept
      </button>
      <button
        type="button"
        aria-label={`Decline ${name}`}
        onClick={onDecline}
        className="h-11 border border-edge"
      >
        Decline
      </button>
    </div>
  );
}
