"use client";

import Link from "next/link";
import {
  ArrowUpRight, Banknote, Building2, CalendarClock, ChevronRight, FileBarChart,
  Flag, Globe2, ShieldCheck, Smartphone, Tags,
} from "lucide-react";

import styles from "./settings.module.css";

const GROUPS = [
  {
    label: "Club operations",
    sections: [
      { key: "club", label: "Club profile", description: "Club name, golfer sign-up, support contacts and handicap limits.", icon: Building2 },
      { key: "booking", label: "Booking", description: "Set the booking window, group size and daily reminders.", icon: CalendarClock },
      { key: "prices", label: "Tee time pricing", description: "Set weekly rates, course closures and special rates by time.", icon: Tags },
      { key: "payments", label: "Payments", description: "Set guest payment requirements and who receives payment alerts.", icon: Banknote },
    ],
  },
  {
    label: "Communications",
    sections: [
      { key: "reports", label: "Report emails", description: "Choose when the club sends its daily reports and who receives them.", icon: FileBarChart },
    ],
  },
  {
    label: "Apps and access",
    sections: [
      { key: "app", label: "App updates", description: "Manage supported app versions, store links and update delivery.", icon: Smartphone },
      { key: "flags", label: "Feature flags", description: "Manage feature availability and rollouts in the mobile app.", icon: Flag },
      { key: "website", label: "Website CMS", description: "Manage the password for the club’s website editor.", icon: Globe2 },
    ],
  },
] as const;

export const SETTINGS_SECTIONS = GROUPS.flatMap((group) => [...group.sections]);
export type SectionKey = (typeof SETTINGS_SECTIONS)[number]["key"];
export const SETTINGS_SECTION_KEYS = SETTINGS_SECTIONS.map((section) => section.key);

export function SettingsNavigation({
  active, onChange, invalidSections, isAdmin,
}: {
  active: SectionKey;
  onChange: (section: SectionKey) => void;
  invalidSections: ReadonlySet<SectionKey>;
  isAdmin: boolean;
}) {
  const canSee = (section: SectionKey) => section !== "website" || isAdmin;

  return (
    <aside className={styles.aside}>
      <label className={styles.mobileNav}>
        <span className="sr-only">Settings section</span>
        <select aria-label="Settings section" value={active} onChange={(event) => onChange(event.target.value as SectionKey)}>
          {SETTINGS_SECTIONS.filter(({ key }) => canSee(key)).map(({ key, label }) => (
            <option key={key} value={key}>{label}{invalidSections.has(key) ? " (needs attention)" : ""}</option>
          ))}
        </select>
      </label>

      <nav className={styles.navigation} aria-label="Settings sections">
        {GROUPS.map(({ label, sections }) => (
          <div className={styles.navGroup} key={label}>
            <p>{label}</p>
            {sections.filter(({ key }) => canSee(key)).map(({ key, label: name, icon: Icon }) => (
              <button key={key} type="button" aria-current={active === key ? "page" : undefined} onClick={() => onChange(key)}>
                <Icon aria-hidden className="size-4 shrink-0" />
                <span>{name}</span>
                {invalidSections.has(key) ? <span className={styles.invalid}><span className="sr-only">Needs attention</span></span> : null}
                {active === key ? <ChevronRight aria-hidden className="ml-auto size-3.5 shrink-0" /> : null}
              </button>
            ))}
            {label === "Apps and access" && isAdmin ? (
              <Link href="/roles">
                <ShieldCheck aria-hidden className="size-4 shrink-0" />
                <span>Roles and permissions</span>
                <ArrowUpRight aria-hidden className="ml-auto size-3.5 shrink-0" />
              </Link>
            ) : null}
          </div>
        ))}
      </nav>
      {isAdmin ? <Link href="/roles" className={styles.mobileRoles}><ShieldCheck className="size-4" aria-hidden /> Roles and permissions <ArrowUpRight className="size-3.5" aria-hidden /></Link> : null}
    </aside>
  );
}
