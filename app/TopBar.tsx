"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useAccount } from "./account";
import FriendList from "./FriendList";
import InviteAnswer from "./InviteAnswer";
import { usePlan } from "./PlanProvider";
import ProfilePicture from "./ProfilePicture";
import { applyTheme, useDark, useSettings } from "./settings";
import SettingsDialog from "./SettingsDialog";
import { useAlerts, type Alert } from "./useAlerts";

type DropDownName = "Alerts" | "Friends" | "Menu";

// The logo and icons at the top of every page.
export default function TopBar() {
  const [open, setOpen] = useState<DropDownName>();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const bar = useRef<HTMLElement>(null);
  const { alerts, unseen, markSeen } = useAlerts();
  const { theme } = useSettings();
  const dark = useDark();
  const { plan } = usePlan();
  const picture = useAccount()?.picture;

  // For when another tab changes it. It has to be before the map is drawn again.
  useLayoutEffect(applyTheme, [theme, dark]);

  // Alerts count as seen while the list is open.
  useEffect(() => {
    if (open === "Alerts" && unseen > 0) markSeen();
  }, [open, unseen, markSeen]);

  // Close on a click anywhere else, or on Escape.
  useEffect(() => {
    if (!open) return;
    const press = ({ target }: PointerEvent) => {
      if (target instanceof Element && target.closest("[data-drop-down]")) return;
      setOpen(undefined);
    };
    const key = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      bar.current?.querySelector<HTMLElement>("[aria-expanded=true]")?.focus();
      setOpen(undefined);
    };
    document.addEventListener("pointerdown", press);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", press);
      document.removeEventListener("keydown", key);
    };
  }, [open]);

  const dropDown = (name: DropDownName) => ({
    name,
    open: open === name,
    onToggle: () => setOpen(open === name ? undefined : name),
  });

  return (
    <header
      ref={bar}
      className="relative z-20 flex h-[9dvh] min-h-16 shrink-0 items-center gap-3 border-b border-field px-4 sm:gap-6"
    >
      {/* The link alone does nothing when you're already on the main page. */}
      <Link href="/" onClick={() => window.scrollTo(0, 0)} className="mr-auto min-w-0">
        <Image
          src="/logo.svg"
          alt="OMW, back to the main page"
          width={884}
          height={246}
          loading="eager"
          className="h-8 w-auto min-w-0 object-contain object-left md:h-11 dark:invert"
        />
      </Link>

      <DropDown
        {...dropDown("Alerts")}
        fresh={open === "Alerts" ? 0 : unseen}
        icon={
          <>
            <path d="M4 17h16l-2-3V9a6 6 0 0 0-12 0v5z" />
            <path d="M10 20h4" />
          </>
        }
      >
        <AlertList alerts={alerts} />
      </DropDown>

      <DropDown
        {...dropDown("Friends")}
        fresh={plan?.people.received.length} // until they're answered
        icon={
          <>
            <circle cx="8" cy="7" r="3" />
            <path d="M2 20c0-5 2-8 6-8s6 3 6 8" />
            <circle cx="17" cy="7" r="3" />
            <path d="M15 12.300c4-1 7 2 7 7.700" />
          </>
        }
      >
        <FriendList onLeave={() => setOpen(undefined)} />
      </DropDown>

      <Link href="/profile" className="flex flex-col items-center text-sm">
        {picture ? (
          <ProfilePicture picture={picture} className="m-px size-8 text-lg" />
        ) : (
          <Icon>
            <circle cx="12" cy="7" r="3" />
            <path d="M6 20c0-5 2-8 6-8s6 3 6 8" />
          </Icon>
        )}
        Profile
      </Link>

      <DropDown {...dropDown("Menu")} icon={<path d="M2 6h20M8 12h14M13 18h9" />}>
        <button
          type="button"
          onClick={() => {
            setOpen(undefined);
            setSettingsOpen(true);
          }}
          className="-m-2 block w-[calc(100%+1rem)] p-2 text-left text-lg hover:bg-soft"
        >
          Settings
        </button>
      </DropDown>

      {settingsOpen && <SettingsDialog onClose={() => setSettingsOpen(false)} />}
    </header>
  );
}

function DropDown({
  name,
  icon,
  fresh = 0,
  open,
  onToggle,
  children,
}: {
  name: DropDownName;
  icon: React.ReactNode;
  fresh?: number; // how many new things are inside
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  return (
    // On a phone it opens across the screen, otherwise under its own icon.
    <div data-drop-down className="flex items-center self-stretch sm:relative">
      <button
        type="button"
        aria-expanded={open}
        aria-label={fresh ? `${name}, ${fresh} new` : name}
        onClick={onToggle}
        className="relative flex cursor-pointer flex-col items-center text-sm"
      >
        <Icon open={open}>{icon}</Icon>
        {fresh > 0 && (
          <span className="absolute top-0.5 left-1/2 ml-1 size-3 rounded-full border-2 border-paper bg-mark" />
        )}
        {name}
      </button>
      {open && (
        <div className="absolute inset-x-4 top-full mt-2 max-h-[80dvh] overflow-y-auto border border-field bg-paper p-4 shadow-lg sm:right-0 sm:left-auto sm:w-80">
          {children}
        </div>
      )}
    </div>
  );
}

function Icon({ open = false, children }: { open?: boolean; children: React.ReactNode }) {
  return (
    <span className={`border border-transparent p-1 ${open ? "bg-soft" : ""}`}>
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className="size-6 fill-none stroke-current"
        strokeWidth="1.5"
      >
        {children}
      </svg>
    </span>
  );
}

function AlertList({ alerts }: { alerts: Alert[] }) {
  const { plan, error } = usePlan();
  const { alertMinutes } = useSettings();

  return (
    <>
      <h2 className="text-xl">Alerts</h2>
      {alerts.length > 0 && (
        <ul className="mt-2 space-y-3">
          {alerts.map((alert) => (
            <li key={alert.key} className="border-l-4 border-mark pl-3 wrap-anywhere">
              <p>{alert.title}</p>
              <p className="text-sm text-quiet">{alert.detail}</p>
              {alert.invite && <InviteAnswer invite={alert.invite} />}
            </li>
          ))}
        </ul>
      )}
      {alerts.length === 0 && (
        <p className="mt-1 text-quiet">
          {!plan && error
            ? error
            : `No alerts right now. One shows up here ${alertMinutes} min before you need to leave.`}
        </p>
      )}
    </>
  );
}
