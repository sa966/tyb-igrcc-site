"use client";

import { useCallback, useEffect, useId, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Loader2, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { isAxiosError } from "axios";

import { PageTitle } from "@/components/ops/page-kit";
import { useMyAccess } from "@/hooks/use-access";
import { WebsiteCmsCard } from "./website-cms-card";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { usePatchSystemSettings, useSystemSettings } from "@/hooks/api/use-settings";
import { sendDailyReportNow, type SystemSettingsSnapshot } from "@/api/agents/settings";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { FeatureFlagsEditor, featureFlagsPayload, parseFeatureFlags, validateFeatureFlags, type FeatureFlagForm } from "./feature-flags-editor";
import { useUrlState } from "@/hooks/use-url-state";
import { canAccessRoute } from "@/lib/roles";
import { SettingsNavigation, SETTINGS_SECTIONS, SETTINGS_SECTION_KEYS, type SectionKey } from "./settings-navigation";
import styles from "./settings.module.css";

const WEEKDAYS = [
  { key: "monday", label: "Monday" },
  { key: "tuesday", label: "Tuesday" },
  { key: "wednesday", label: "Wednesday" },
  { key: "thursday", label: "Thursday" },
  { key: "friday", label: "Friday" },
  { key: "saturday", label: "Saturday" },
  { key: "sunday", label: "Sunday" },
] as const;

type WeekdayKey = typeof WEEKDAYS[number]["key"];

const DEFAULT_CLOSED_REASON = "Course maintenance";

/** A recurring time band within a weekday (inclusive of both ends). Tee times
 *  inside it use its prices/flags; outside every band they use the day's. */
type PriceBandFormEntry = {
  start: string;
  end: string;
  memberPrice: string;
  nonMemberPrice: string;
  label: string;
  womenOnly: boolean;
  /** Only on the last <weekday> of the month; overrides the weekly bands then. */
  lastOfMonth: boolean;
};

type PriceBandPayload = {
  start: string;
  end: string;
  memberPrice: number;
  nonMemberPrice: number;
  label: string;
  womenOnly: boolean;
  /** Only on the last <weekday> of the month; overrides the weekly bands then. */
  lastOfMonth: boolean;
};

const BAND_LABEL_MAX = 60;

type DayPricingFormEntry = {
  isOpen: boolean;
  memberPrice: string;
  nonMemberPrice: string;
  /** Shown to golfers on a closed day, e.g. "Course maintenance". */
  closedReason: string;
  bands: PriceBandFormEntry[];
  /** "HH:MM" after which golfers can't book that day's tee times ("" = no cut-off). */
  bookingClosesAt?: string;
};

type TeeTimeDayPricingFormState = Record<WeekdayKey, DayPricingFormEntry>;

type GeneralSettingsState = {
  appName: string;
  supportEmail: string;
  registrationEnabled: boolean;
};

/** Club contacts shown in the app's Help & support screen (saved as
 *  `support`). Blank = that option is hidden from golfers. */
type SupportContactsState = {
  email: string;
  phone: string;
  whatsapp: string;
};

type BookingSettingsState = {
  bookingWindowDays: string;
  maxPlayersPerTeeTime: string;
};

type HandicapSettingsState = {
  maxHandicap: string;
  minHandicap: string;
};

type PaymentSettingsState = {
  greenFeeAmount: string;
  paymentCurrency: string;
  enforceGuestGreenFeeBeforeActivation: boolean;
};

type NotificationSettingsState = {
  notificationEmailEnabled: boolean;
  notificationPushEnabled: boolean;
  notificationInAppEnabled: boolean;
  paymentNotificationEmails: string;
};

/** Mobile app update policy, read by the app (before login) from the public
 *  config endpoint. Form and payload share a shape -- everything is a string
 *  or a switch. */
type AppUpdateSettingsState = {
  /** Lowest app store version allowed, e.g. "1.2.0". Older installs are
   *  blocked behind an "Update required" screen. Blank = no minimum. */
  minAndroidVersion: string;
  minIosVersion: string;
  androidStoreUrl: string;
  iosStoreUrl: string;
  /** Optional extra copy on the update screen. */
  message: string;
  /** Download published OTA updates in the background; the app uses them
   *  from the next launch (never a restart prompt). */
  forceOtaUpdates: boolean;
};

const DEFAULT_ANDROID_STORE_URL = "https://play.google.com/store/apps/details?id=com.tyb.igcc";

/** Daily "book a round" nudge (saved as `booking_nudge`). Golfers with no
 *  booking in the next `lookaheadDays` get one push a day at their own
 *  chosen time, or `defaultTime` (club local time) if they never picked. */
type BookingNudgeFormState = {
  enabledGlobally: boolean;
  defaultTime: string;
  lookaheadDays: string;
};

type BookingNudgePayload = {
  enabledGlobally: boolean;
  defaultTime: string;
  lookaheadDays: number;
};

/** Daily report emails (saved as `reports`): yesterday's financial report and
 *  app statistics, each sent at its time (club local time) to its recipients. */
type ReportsFormState = {
  financialEnabled: boolean;
  financialRecipients: string;
  financialTime: string;
  appStatsEnabled: boolean;
  appStatsRecipients: string;
  appStatsTime: string;
};

type ReportsPayload = Omit<ReportsFormState, "financialRecipients" | "appStatsRecipients"> & {
  financialRecipients: string[];
  appStatsRecipients: string[];
};

const REPORT_KINDS = [
  { key: "financial", field: "financial", label: "Daily financial report", about: "Yesterday's figures with the full report attached (Excel and PDF)." },
  { key: "app_stats", field: "appStats", label: "Daily app statistics", about: "Yesterday's app activity compared with the day before, with the Excel report attached." },
] as const;

type SystemSettingsFormState = {
  general: GeneralSettingsState;
  booking: BookingSettingsState;
  handicap: HandicapSettingsState;
  payment: PaymentSettingsState;
  notification: NotificationSettingsState;
  teeTimePricing: TeeTimeDayPricingFormState;
  appUpdate: AppUpdateSettingsState;
  bookingNudge: BookingNudgeFormState;
  reports: ReportsFormState;
  support: SupportContactsState;
  featureFlags: FeatureFlagForm[];
};

type DayPricingPayloadEntry = {
  isOpen: boolean;
  memberPrice: number;
  nonMemberPrice: number;
  closedReason: string;
  bands: PriceBandPayload[];
  bookingClosesAt?: string;
};

type SystemSettingsPayload = {
  general: {
    appName: string;
    supportEmail: string;
    registrationEnabled: boolean;
  };
  booking: {
    bookingWindowDays: number;
    maxPlayersPerTeeTime: number;
  };
  handicap: {
    maxHandicap: number;
    minHandicap: number;
  };
  payment: {
    greenFeeAmount: number;
    paymentCurrency: string;
    enforceGuestGreenFeeBeforeActivation: boolean;
  };
  notification: {
    notificationEmailEnabled: boolean;
    notificationPushEnabled: boolean;
    notificationInAppEnabled: boolean;
    paymentNotificationEmails: string[];
  };
  teeTimePricing: Record<WeekdayKey, DayPricingPayloadEntry>;
  appUpdate: AppUpdateSettingsState;
  bookingNudge: BookingNudgePayload;
  reports: ReportsPayload;
  support: SupportContactsState;
  featureFlags: FeatureFlagForm[];
};

const DEFAULT_FORM: SystemSettingsFormState = {
  general: {
    appName: "TYB Golf",
    supportEmail: "support@tybigrcc.ng",
    registrationEnabled: true,
  },
  booking: {
    bookingWindowDays: "30",
    maxPlayersPerTeeTime: "4",
  },
  handicap: {
    maxHandicap: "54",
    minHandicap: "0",
  },
  payment: {
    greenFeeAmount: "10000",
    paymentCurrency: "NGN",
    enforceGuestGreenFeeBeforeActivation: true,
  },
  notification: {
    notificationEmailEnabled: true,
    notificationPushEnabled: true,
    notificationInAppEnabled: true,
    paymentNotificationEmails: "",
  },
  teeTimePricing: {
    monday: { isOpen: false, memberPrice: "1000", nonMemberPrice: "10000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
    tuesday: { isOpen: true, memberPrice: "1000", nonMemberPrice: "10000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
    wednesday: { isOpen: true, memberPrice: "2000", nonMemberPrice: "12000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
    thursday: {
      isOpen: true,
      memberPrice: "3000",
      nonMemberPrice: "13000",
      closedReason: DEFAULT_CLOSED_REASON,
      bands: [
        {
          start: "05:30",
          end: "12:00",
          memberPrice: "3000",
          nonMemberPrice: "13000",
          label: "Ladies Kitty",
          womenOnly: true,
          lastOfMonth: false,
        },
        {
          start: "05:30",
          end: "12:00",
          memberPrice: "5000",
          nonMemberPrice: "15000",
          label: "Ladies Kitty",
          womenOnly: true,
          lastOfMonth: true,
        },
      ],
    },
    friday: { isOpen: true, memberPrice: "1000", nonMemberPrice: "10000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
    saturday: { isOpen: true, memberPrice: "3000", nonMemberPrice: "13000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
    sunday: { isOpen: true, memberPrice: "1000", nonMemberPrice: "10000", closedReason: DEFAULT_CLOSED_REASON, bands: [] },
  },
  appUpdate: {
    minAndroidVersion: "",
    minIosVersion: "",
    androidStoreUrl: DEFAULT_ANDROID_STORE_URL,
    iosStoreUrl: "",
    message: "",
    forceOtaUpdates: true,
  },
  bookingNudge: {
    enabledGlobally: true,
    defaultTime: "08:00",
    lookaheadDays: "7",
  },
  reports: {
    financialEnabled: false,
    financialRecipients: "",
    financialTime: "07:00",
    appStatsEnabled: false,
    appStatsRecipients: "",
    appStatsTime: "07:00",
  },
  support: { email: "", phone: "", whatsapp: "" },
  featureFlags: [],
};

export function SettingsPage(): React.ReactElement {
  const { data: myAccess } = useMyAccess();
  const canViewSettings = Boolean(myAccess?.is_admin || myAccess?.permissions.settings);
  const canManageSettings = Boolean(myAccess?.is_admin || myAccess?.permissions.settings === "manage");
  const settingsQuery = useSystemSettings(canViewSettings);
  const patchMutation = usePatchSystemSettings();
  const [requestedSection, setSection] = useUrlState<SectionKey>("section", "club", SETTINGS_SECTION_KEYS, "push");
  const section = requestedSection === "website" && !myAccess?.is_admin ? "club" : requestedSection;
  const activeSection = SETTINGS_SECTIONS.find((item) => item.key === section) ?? SETTINGS_SECTIONS[0];
  const [formState, setFormState] = useState<SystemSettingsFormState>(DEFAULT_FORM);
  const [baseline, setBaseline] = useState<{ form: SystemSettingsFormState; version: string | null } | null>(null);
  const [hasConflict, setHasConflict] = useState(false);
  const [showErrors, setShowErrors] = useState(false);
  const [serverErrors, setServerErrors] = useState<FormErrors>({});

  const loadSnapshot = useCallback((snapshot: SystemSettingsSnapshot) => {
    const form = extractFormState(snapshot.settings);
    setBaseline({ form, version: snapshot.version });
    setFormState(form);
    setHasConflict(false);
    setShowErrors(false);
    setServerErrors({});
  }, []);

  useEffect(() => {
    setServerErrors({});
  }, [formState]);

  useEffect(() => {
    if (!baseline && settingsQuery.data && !settingsQuery.isFetching) loadSnapshot(settingsQuery.data);
  }, [baseline, settingsQuery.data, settingsQuery.isFetching, loadSnapshot]);

  const errors = showErrors ? { ...serverErrors, ...validateForm(formState) } : serverErrors;
  const invalidSections = new Set(Object.keys(errors).map(sectionForErrorKey).filter((key) => key !== null));
  const dirty = Boolean(baseline && JSON.stringify(formState) !== JSON.stringify(baseline.form));
  const canSave = canManageSettings && dirty && Boolean(baseline) && !hasConflict && !patchMutation.isPending;

  const reloadLatest = async () => {
    const result = await settingsQuery.refetch();
    if (result.isSuccess && result.data) loadSnapshot(result.data);
    else toast.error(getErrorMessage(result.error, "Couldn't reload the settings"));
  };

  function discardChanges() {
    if (!baseline) return;
    setFormState(baseline.form);
    setShowErrors(false);
    setServerErrors({});
  }

  const save = () => {
    if (!canSave || !baseline) return;
    const invalid = validateForm(formState);
    if (Object.keys(invalid).length > 0) {
      setShowErrors(true);
      const first = sectionForErrorKey(Object.keys(invalid)[0]);
      if (first) setSection(first);
      toast.error("Fix the highlighted fields");
      return;
    }
    patchMutation.mutate(
      { sections: buildPatchSections(formState), version: baseline.version },
      {
        onSuccess: (snapshot) => {
          toast.success("Settings saved");
          loadSnapshot(snapshot);
        },
        onError: (error: unknown) => {
          if (isConflictError(error)) {
            setHasConflict(true);
            toast.error("Someone else changed the settings");
            return;
          }
          const fieldErrors = extractServerFieldErrors(error);
          if (Object.keys(fieldErrors).length > 0) {
            setServerErrors(fieldErrors);
            const first = sectionForErrorKey(Object.keys(fieldErrors)[0]);
            if (first) setSection(first);
          }
          toast.error(getErrorMessage(error, "Couldn't save the settings"));
        },
      },
    );
  };

  const [sendingReport, setSendingReport] = useState<string | null>(null);
  const sendReportNow = (kind: "financial" | "app_stats") => {
    if (!canManageSettings) return;
    setSendingReport(kind);
    sendDailyReportNow(kind)
      .then((result) => toast.success("Report sent", { description: `Sent to ${result.sent} of ${result.recipients} addresses.` }))
      .catch((error) => toast.error(getErrorMessage(error, "Couldn't send the report")))
      .finally(() => setSendingReport(null));
  };

  const set = <K extends keyof SystemSettingsFormState>(key: K, patch: Partial<SystemSettingsFormState[K]>) =>
    setFormState((prev) => ({ ...prev, [key]: { ...prev[key], ...patch } }));

  return (
    <div className={styles.settings}>
      <PageTitle title="Settings" />

      {hasConflict ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
          <span>Someone else saved settings. Reload the saved version to replace your draft.</span>
          <Button size="sm" variant="outline" disabled={settingsQuery.isFetching} onClick={() => void reloadLatest()}>
            Reload saved settings
          </Button>
        </div>
      ) : null}

      {myAccess && !canViewSettings ? (
        <p role="status" className={styles.message}>You don’t have access to system settings.</p>
      ) : settingsQuery.error && !baseline ? (
        <div role="alert" className={styles.message}>
          <p>{getErrorMessage(settingsQuery.error, "Couldn't load the settings")}</p>
          <Button size="sm" variant="outline" onClick={() => void reloadLatest()}>Try again</Button>
        </div>
      ) : !baseline ? (
        <div role="status" className={styles.message}>
          <Loader2 className="size-4 animate-spin" aria-hidden /> Loading settings…
        </div>
      ) : (
        <div className={styles.layout}>
          <SettingsNavigation active={section} onChange={setSection} invalidSections={invalidSections} isAdmin={Boolean(myAccess?.is_admin)} />
          <div className={styles.content}>
            <header className={styles.sectionHeader}>
              <div>
                <h2>{activeSection.label}</h2>
                <p>{activeSection.description}</p>
              </div>
              {!canManageSettings ? <span className={styles.readOnly}>Read-only</span> : null}
            </header>

          <fieldset disabled={!canManageSettings || patchMutation.isPending} className={styles.fields} aria-busy={patchMutation.isPending}>
            <legend className="sr-only">{activeSection.label} settings</legend>
            {section === "club" ? (
              <>
                <Card title="General">
                  <Field label="Club name" value={formState.general.appName} onChange={(v) => set("general", { appName: v })} />
                  <Toggle
                    label="Golfers can sign up"
                    checked={formState.general.registrationEnabled}
                    onChange={(v) => set("general", { registrationEnabled: v })}
                  />
                </Card>
                <Card title="Support contacts">
                  <Field
                    label="Email"
                    inputMode="email"
                    value={formState.support.email || formState.general.supportEmail}
                    error={errors["support.email"]}
                    onChange={(v) =>
                      setFormState((prev) => ({
                        ...prev,
                        // One address: the app's help screen and the emails' sign-off.
                        support: { ...prev.support, email: v },
                        general: { ...prev.general, supportEmail: v },
                      }))
                    }
                  />
                  <Field label="Phone" inputMode="tel" value={formState.support.phone} error={errors["support.phone"]} onChange={(v) => set("support", { phone: v })} />
                  <Field label="WhatsApp" inputMode="tel" value={formState.support.whatsapp} error={errors["support.whatsapp"]} onChange={(v) => set("support", { whatsapp: v })} />
                </Card>
                <Card title="Handicap range">
                  <Field label="Lowest" inputMode="decimal" value={formState.handicap.minHandicap} error={errors["handicap.minHandicap"]} onChange={(v) => set("handicap", { minHandicap: v })} />
                  <Field label="Highest" inputMode="decimal" value={formState.handicap.maxHandicap} error={errors["handicap.maxHandicap"]} onChange={(v) => set("handicap", { maxHandicap: v })} />
                </Card>
              </>
            ) : null}

            {section === "booking" ? (
              <>
                <Card title="Booking limits">
                  <Field
                    label="Book up to (days ahead)"
                    inputMode="numeric"
                    value={formState.booking.bookingWindowDays}
                    error={errors["booking.bookingWindowDays"]}
                    onChange={(v) => set("booking", { bookingWindowDays: v })}
                  />
                  <Field
                    label="Players per tee time"
                    inputMode="numeric"
                    value={formState.booking.maxPlayersPerTeeTime}
                    error={errors["booking.maxPlayersPerTeeTime"]}
                    onChange={(v) => set("booking", { maxPlayersPerTeeTime: v })}
                  />
                </Card>
                <Card title="Booking reminders">
                  <Toggle label="Send daily reminders" checked={formState.bookingNudge.enabledGlobally} onChange={(v) => set("bookingNudge", { enabledGlobally: v })} />
                  <Field label="Time" type="time" value={formState.bookingNudge.defaultTime} error={errors["bookingNudge.defaultTime"]} onChange={(v) => set("bookingNudge", { defaultTime: v })} />
                  <Field
                    label="Skip golfers booked in the next (days)"
                    inputMode="numeric"
                    value={formState.bookingNudge.lookaheadDays}
                    error={errors["bookingNudge.lookaheadDays"]}
                    onChange={(v) => set("bookingNudge", { lookaheadDays: v })}
                  />
                </Card>
              </>
            ) : null}

            {section === "reports" ? (
              <>
                {REPORT_KINDS.map((kind) => (
                  <Card key={kind.key} title={kind.label}>
                    <Toggle
                      label="Send every day"
                      checked={formState.reports[`${kind.field}Enabled`]}
                      onChange={(v) => set("reports", { [`${kind.field}Enabled`]: v })}
                    />
                    <Field
                      label="Send at"
                      type="time"
                      value={formState.reports[`${kind.field}Time`]}
                      error={errors[`reports.${kind.field}Time`]}
                      onChange={(v) => set("reports", { [`${kind.field}Time`]: v })}
                    />
                    <Field
                      label="Send to"
                      inputMode="email"
                      placeholder="name@example.com, name2@example.com"
                      value={formState.reports[`${kind.field}Recipients`]}
                      error={errors[`reports.${kind.field}Recipients`]}
                      onChange={(v) => set("reports", { [`${kind.field}Recipients`]: v })}
                    />
                    <Row label="Send yesterday's now">
                      <div className="flex flex-wrap items-center gap-3">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={sendingReport !== null}
                          onClick={() => sendReportNow(kind.key)}
                        >
                          {sendingReport === kind.key ? <Loader2 className="size-4 animate-spin" /> : null}
                          Send now
                        </Button>
                        <span className="text-xs text-muted-foreground">{kind.about} Uses the saved addresses.</span>
                      </div>
                    </Row>
                  </Card>
                ))}
              </>
            ) : null}

            {section === "prices" ? (
              <Card title="Tee time prices" flush>
                <div className={styles.priceHead}>
                  <span>Day</span>
                  <span>Open</span>
                  <span>Member (₦)</span>
                  <span>Non-member (₦)</span>
                  <span>Bookings close</span>
                </div>
                <div className="divide-y divide-border">
                  {WEEKDAYS.map((day) => (
                    <DayPrices
                      key={day.key}
                      dayKey={day.key}
                      label={day.label}
                      entry={formState.teeTimePricing[day.key]}
                      errors={errors}
                      onChange={(next) =>
                        setFormState((prev) => ({ ...prev, teeTimePricing: { ...prev.teeTimePricing, [day.key]: next } }))
                      }
                    />
                  ))}
                </div>
              </Card>
            ) : null}

            {section === "payments" ? (
              <>
                <Card title="Guests">
                  <Field
                    label="Green fee (₦)"
                    inputMode="numeric"
                    value={formState.payment.greenFeeAmount}
                    error={errors["payment.greenFeeAmount"]}
                    onChange={(v) => set("payment", { greenFeeAmount: v })}
                  />
                  <Toggle
                    label="Guests pay before they play"
                    checked={formState.payment.enforceGuestGreenFeeBeforeActivation}
                    onChange={(v) => set("payment", { enforceGuestGreenFeeBeforeActivation: v })}
                  />
                </Card>
                <Card title="Payment alerts">
                  <Field
                    label="Email these addresses (comma-separated)"
                    inputMode="email"
                    value={formState.notification.paymentNotificationEmails}
                    onChange={(v) => set("notification", { paymentNotificationEmails: v })}
                  />
                </Card>
                {canAccessRoute(myAccess, "/payments/infrastructure") ? (
                  <Card title="Payment setup">
                    <Row label="Types, accounts and split rules">
                      <Button asChild size="sm" variant="outline">
                        <Link href="/payments/infrastructure">Open payment setup <ArrowUpRight aria-hidden className="size-3.5" /></Link>
                      </Button>
                    </Row>
                  </Card>
                ) : null}
              </>
            ) : null}

            {section === "app" ? (
              <Card title="Version requirements">
                <Field label="Minimum Android version" placeholder="1.2.0" value={formState.appUpdate.minAndroidVersion} onChange={(v) => set("appUpdate", { minAndroidVersion: v })} />
                <Field label="Minimum iOS version" placeholder="1.2.0" value={formState.appUpdate.minIosVersion} onChange={(v) => set("appUpdate", { minIosVersion: v })} />
                <Field label="Play Store link" value={formState.appUpdate.androidStoreUrl} onChange={(v) => set("appUpdate", { androidStoreUrl: v })} />
                <Field label="App Store link" value={formState.appUpdate.iosStoreUrl} onChange={(v) => set("appUpdate", { iosStoreUrl: v })} />
                <Field label="Update message" value={formState.appUpdate.message} onChange={(v) => set("appUpdate", { message: v })} />
                <Toggle label="Download app updates in the background (used from the next launch)" checked={formState.appUpdate.forceOtaUpdates} onChange={(v) => set("appUpdate", { forceOtaUpdates: v })} />
              </Card>
            ) : null}

            {section === "website" && myAccess?.is_admin ? <WebsiteCmsCard /> : null}

            {section === "flags" ? (
              <FeatureFlagsEditor
                flags={formState.featureFlags}
                onChange={(featureFlags) => setFormState((prev) => ({ ...prev, featureFlags }))}
                errors={errors}
              />
            ) : null}
          </fieldset>
          {canManageSettings && dirty ? (
            <div className={styles.saveBar}>
              <span role="status">{patchMutation.isPending ? "Saving settings…" : "Unsaved changes"}</span>
              <div className={styles.saveActions}>
                <Button type="button" variant="outline" onClick={discardChanges} disabled={patchMutation.isPending || hasConflict}>Discard changes</Button>
                <Button type="button" onClick={save} disabled={!canSave}>
                  {patchMutation.isPending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
                  Save changes
                </Button>
              </div>
            </div>
          ) : null}
          </div>
        </div>
      )}
    </div>
  );
}

type FormErrors = Record<string, string>;

const INPUT =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

/** A titled block of label/value rows. */
function Card({ title, children, flush }: { title: string; children: React.ReactNode; flush?: boolean }) {
  return (
    <section className={styles.card}>
      <h3>{title}</h3>
      <div className={flush ? undefined : "divide-y divide-border"}>{children}</div>
    </section>
  );
}

function Row({ label, children, error, inputId }: { label: string; children: React.ReactNode; error?: string; inputId?: string }) {
  return (
    <div className={styles.row}>
      {inputId ? <label htmlFor={inputId}>{label}</label> : <span>{label}</span>}
      <div className="min-w-0">
        {children}
        {error ? <p id={inputId ? `${inputId}-error` : undefined} className="mt-1 text-xs text-red-700">{error}</p> : null}
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  inputMode,
  error,
  type = "text",
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  inputMode?: React.HTMLAttributes<HTMLInputElement>["inputMode"];
  error?: string;
  type?: string;
  placeholder?: string;
}) {
  const inputId = useId();
  return (
    <Row label={label} error={error} inputId={inputId}>
      <input
        id={inputId}
        type={type}
        value={value}
        inputMode={inputMode}
        placeholder={placeholder}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${inputId}-error` : undefined}
        onChange={(event) => onChange(event.target.value)}
        className={cn(INPUT, "max-w-md", error && "border-red-500")}
      />
    </Row>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  const inputId = useId();
  return (
    <Row label={label} inputId={inputId}>
      <Switch id={inputId} checked={checked} onCheckedChange={onChange} />
    </Row>
  );
}

/** One weekday: open or closed, its two prices, the booking cut-off and its special rates. */
function DayPrices({
  dayKey,
  label,
  entry,
  errors,
  onChange,
}: {
  dayKey: WeekdayKey;
  label: string;
  entry: DayPricingFormEntry;
  errors: FormErrors;
  onChange: (next: DayPricingFormEntry) => void;
}) {
  const err = (field: string) => errors[`teeTimePricing.${dayKey}.${field}`];
  const bandErr = (i: number, field: string) => errors[`teeTimePricing.${dayKey}.bands.${i}.${field}`];
  const updateBand = (i: number, patch: Partial<PriceBandFormEntry>) =>
    onChange({ ...entry, bands: entry.bands.map((b, j) => (j === i ? { ...b, ...patch } : b)) });

  return (
    <div className="flex flex-col gap-3 px-4 py-3">
      <div className={styles.priceRow}>
        <span className="text-sm font-medium text-foreground">{label}</span>
        <Switch checked={entry.isOpen} onCheckedChange={(v) => onChange({ ...entry, isOpen: v })} aria-label={`${label} open`} />
        {entry.isOpen ? (
          <>
            <label className={styles.priceLabel}>
              <span>Member (₦)</span>
              <input
                inputMode="numeric"
                aria-label={`${label} member price`}
                value={entry.memberPrice}
                onChange={(e) => onChange({ ...entry, memberPrice: e.target.value })}
                className={cn(INPUT, err("memberPrice") && "border-red-500")}
              />
            </label>
            <label className={styles.priceLabel}>
              <span>Non-member (₦)</span>
              <input
                inputMode="numeric"
                aria-label={`${label} non-member price`}
                value={entry.nonMemberPrice}
                onChange={(e) => onChange({ ...entry, nonMemberPrice: e.target.value })}
                className={cn(INPUT, err("nonMemberPrice") && "border-red-500")}
              />
            </label>
            <label className={styles.priceLabel}>
              <span>Bookings close</span>
              <input
                type="time"
                aria-label={`${label} bookings close`}
                value={entry.bookingClosesAt ?? ""}
                onChange={(e) => onChange({ ...entry, bookingClosesAt: e.target.value })}
                className={cn(INPUT, err("bookingClosesAt") && "border-red-500")}
              />
            </label>
          </>
        ) : (
          <input
            aria-label={`${label} closed message`}
            placeholder={DEFAULT_CLOSED_REASON}
            maxLength={80}
            value={entry.closedReason}
            onChange={(e) => onChange({ ...entry, closedReason: e.target.value })}
            className={cn(INPUT, "col-span-2", styles.closedMessage)}
          />
        )}
      </div>

      {[err("memberPrice"), err("nonMemberPrice"), err("bookingClosesAt"), err("server")].filter(Boolean).map((m) => (
        <p key={m} className="text-xs text-red-600">
          {m}
        </p>
      ))}

      {entry.isOpen ? (
        <div className="flex flex-col gap-2">
          {entry.bands.map((band, i) => {
            const bandErrors = ["start", "end", "memberPrice", "nonMemberPrice", "label", "overlap", "server"]
              .map((f) => bandErr(i, f))
              .filter(Boolean);
            return (
              <div key={i} className="flex flex-col gap-1 rounded-md bg-muted/50 p-2">
                <div className="flex flex-wrap items-center gap-2">
                  <input type="time" aria-label="From" value={band.start} onChange={(e) => updateBand(i, { start: e.target.value })} className={cn(INPUT, "w-28", bandErr(i, "start") && "border-red-500")} />
                  <span className="text-xs text-muted-foreground">to</span>
                  <input type="time" aria-label="Until" value={band.end} onChange={(e) => updateBand(i, { end: e.target.value })} className={cn(INPUT, "w-28", bandErr(i, "end") && "border-red-500")} />
                  <input inputMode="numeric" aria-label="Member price" placeholder="Member" value={band.memberPrice} onChange={(e) => updateBand(i, { memberPrice: e.target.value })} className={cn(INPUT, "w-28", bandErr(i, "memberPrice") && "border-red-500")} />
                  <input inputMode="numeric" aria-label="Non-member price" placeholder="Non-member" value={band.nonMemberPrice} onChange={(e) => updateBand(i, { nonMemberPrice: e.target.value })} className={cn(INPUT, "w-28", bandErr(i, "nonMemberPrice") && "border-red-500")} />
                  <input aria-label="Name" placeholder="Name, e.g. Ladies' morning" maxLength={BAND_LABEL_MAX} value={band.label} onChange={(e) => updateBand(i, { label: e.target.value })} className={cn(INPUT, "min-w-40 flex-1", bandErr(i, "label") && "border-red-500")} />
                  <label className="flex items-center gap-1.5 text-xs text-foreground">
                    <Switch checked={band.womenOnly} onCheckedChange={(v) => updateBand(i, { womenOnly: v })} aria-label="Women only" />
                    Women only
                  </label>
                  <label className="flex items-center gap-1.5 text-xs text-foreground">
                    <Switch checked={band.lastOfMonth} onCheckedChange={(v) => updateBand(i, { lastOfMonth: v })} aria-label="Last week of the month" />
                    Last week only
                  </label>
                  <button
                    type="button"
                    aria-label="Remove special rate"
                    onClick={() => onChange({ ...entry, bands: entry.bands.filter((_, j) => j !== i) })}
                    className="ml-auto inline-flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-destructive"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </div>
                {bandErrors.map((m) => (
                  <p key={m} className="text-xs text-red-600">
                    {m}
                  </p>
                ))}
              </div>
            );
          })}
          <button
            type="button"
            onClick={() =>
              onChange({
                ...entry,
                bands: [
                  ...entry.bands,
                  { start: "", end: "", memberPrice: entry.memberPrice, nonMemberPrice: entry.nonMemberPrice, label: "", womenOnly: false, lastOfMonth: false },
                ],
              })
            }
            className="inline-flex w-fit items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <Plus className="size-3.5" /> Special rate
          </button>
        </div>
      ) : null}
    </div>
  );
}

function extractFormState(value: unknown): SystemSettingsFormState {
  const parsed = parseSystemSettingsValue(value);

  return {
    general: {
      appName: parsed.general.appName ?? DEFAULT_FORM.general.appName,
      supportEmail: parsed.general.supportEmail ?? DEFAULT_FORM.general.supportEmail,
      registrationEnabled: Boolean(
        parsed.general.registrationEnabled ?? DEFAULT_FORM.general.registrationEnabled,
      ),
    },
    booking: {
      bookingWindowDays: String(
        parsed.booking.bookingWindowDays ?? Number(DEFAULT_FORM.booking.bookingWindowDays),
      ),
      maxPlayersPerTeeTime: String(
        parsed.booking.maxPlayersPerTeeTime ?? Number(DEFAULT_FORM.booking.maxPlayersPerTeeTime),
      ),
    },
    handicap: {
      maxHandicap: String(
        parsed.handicap.maxHandicap ?? Number(DEFAULT_FORM.handicap.maxHandicap),
      ),
      minHandicap: String(
        parsed.handicap.minHandicap ?? Number(DEFAULT_FORM.handicap.minHandicap),
      ),
    },
    payment: {
      greenFeeAmount: String(
        parsed.payment.greenFeeAmount ?? Number(DEFAULT_FORM.payment.greenFeeAmount),
      ),
      paymentCurrency: parsed.payment.paymentCurrency ?? DEFAULT_FORM.payment.paymentCurrency,
      enforceGuestGreenFeeBeforeActivation: Boolean(
        parsed.payment.enforceGuestGreenFeeBeforeActivation ??
          DEFAULT_FORM.payment.enforceGuestGreenFeeBeforeActivation,
      ),
    },
    notification: {
      notificationEmailEnabled: Boolean(
        parsed.notification.notificationEmailEnabled ??
          DEFAULT_FORM.notification.notificationEmailEnabled,
      ),
      notificationPushEnabled: Boolean(
        parsed.notification.notificationPushEnabled ??
          DEFAULT_FORM.notification.notificationPushEnabled,
      ),
      notificationInAppEnabled: Boolean(
        parsed.notification.notificationInAppEnabled ??
          DEFAULT_FORM.notification.notificationInAppEnabled,
      ),
      paymentNotificationEmails:
        parsed.notification.paymentNotificationEmails?.join(", ") ??
        DEFAULT_FORM.notification.paymentNotificationEmails,
    },
    appUpdate: { ...parsed.appUpdate },
    support: { ...parsed.support },
    featureFlags: parsed.featureFlags,
    bookingNudge: {
      enabledGlobally: parsed.bookingNudge.enabledGlobally,
      defaultTime: parsed.bookingNudge.defaultTime,
      lookaheadDays: String(parsed.bookingNudge.lookaheadDays),
    },
    reports: {
      ...parsed.reports,
      financialRecipients: parsed.reports.financialRecipients.join(", "),
      appStatsRecipients: parsed.reports.appStatsRecipients.join(", "),
    },
    teeTimePricing: WEEKDAYS.reduce((acc, day) => {
      const parsedDay = parsed.teeTimePricing?.[day.key];
      const defaultDay = DEFAULT_FORM.teeTimePricing[day.key];
      acc[day.key] = {
        isOpen: Boolean(parsedDay?.isOpen ?? defaultDay.isOpen),
        memberPrice: String(parsedDay?.memberPrice ?? Number(defaultDay.memberPrice)),
        nonMemberPrice: String(parsedDay?.nonMemberPrice ?? Number(defaultDay.nonMemberPrice)),
        closedReason: parsedDay?.closedReason || defaultDay.closedReason,
        bookingClosesAt: parsedDay?.bookingClosesAt ?? "",
        bands: parsedDay
          ? parsedDay.bands.map((band) => ({
              start: band.start,
              end: band.end,
              memberPrice: String(band.memberPrice),
              nonMemberPrice: String(band.nonMemberPrice),
              label: band.label,
              womenOnly: band.womenOnly,
              lastOfMonth: band.lastOfMonth,
            }))
          : defaultDay.bands.map((band) => ({ ...band })),
      };
      return acc;
    }, {} as TeeTimeDayPricingFormState),
  };
}

function parseSystemSettingsValue(value: unknown): SystemSettingsPayload {
  try {
    const base =
      typeof value === "string" && value.trim().length > 0 ? JSON.parse(value) : value;

    if (!base || typeof base !== "object") {
      return DEFAULT_PAYLOAD;
    }

    const root = base as Record<string, unknown>;

    return {
      general: normalizeGeneral(root.general),
      booking: normalizeBooking(root.booking),
      handicap: normalizeHandicap(root.handicap),
      payment: normalizePayment(root.payment),
      notification: normalizeNotification(root.notification),
      appUpdate: normalizeAppUpdate(root.app_update ?? root.appUpdate),
      bookingNudge: normalizeBookingNudge(root.booking_nudge ?? root.bookingNudge),
      reports: normalizeReports(root.reports),
      support: normalizeSupport(root.support),
      featureFlags: parseFeatureFlags(root.feature_flags),
      teeTimePricing: normalizeTeeTimeDayPricing(
        root.tee_time_pricing ?? root.tee_time_day_pricing ?? root.teeTimePricing,
      ),
    };
  } catch (error) {
    console.warn("[Settings] Failed to parse settings value", error);
    return DEFAULT_PAYLOAD;
  }
}

const DEFAULT_PAYLOAD: SystemSettingsPayload = {
  general: {
    appName: DEFAULT_FORM.general.appName,
    registrationEnabled: DEFAULT_FORM.general.registrationEnabled,
    supportEmail: DEFAULT_FORM.general.supportEmail,
  },
  booking: {
    bookingWindowDays: Number(DEFAULT_FORM.booking.bookingWindowDays),
    maxPlayersPerTeeTime: Number(DEFAULT_FORM.booking.maxPlayersPerTeeTime),
  },
  handicap: {
    maxHandicap: Number(DEFAULT_FORM.handicap.maxHandicap),
    minHandicap: Number(DEFAULT_FORM.handicap.minHandicap),
  },
  payment: {
    greenFeeAmount: Number(DEFAULT_FORM.payment.greenFeeAmount),
    paymentCurrency: DEFAULT_FORM.payment.paymentCurrency,
    enforceGuestGreenFeeBeforeActivation: DEFAULT_FORM.payment.enforceGuestGreenFeeBeforeActivation,
  },
  notification: {
    notificationEmailEnabled: DEFAULT_FORM.notification.notificationEmailEnabled,
    notificationPushEnabled: DEFAULT_FORM.notification.notificationPushEnabled,
    notificationInAppEnabled: DEFAULT_FORM.notification.notificationInAppEnabled,
    paymentNotificationEmails: DEFAULT_FORM.notification.paymentNotificationEmails
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
  },
  appUpdate: { ...DEFAULT_FORM.appUpdate },
  support: { ...DEFAULT_FORM.support },
  featureFlags: [],
  bookingNudge: {
    enabledGlobally: DEFAULT_FORM.bookingNudge.enabledGlobally,
    defaultTime: DEFAULT_FORM.bookingNudge.defaultTime,
    lookaheadDays: Number(DEFAULT_FORM.bookingNudge.lookaheadDays),
  },
  reports: normalizeReports(undefined),
  teeTimePricing: WEEKDAYS.reduce((acc, day) => {
    const defaultDay = DEFAULT_FORM.teeTimePricing[day.key];
    acc[day.key] = {
      isOpen: defaultDay.isOpen,
      memberPrice: Number(defaultDay.memberPrice),
      nonMemberPrice: Number(defaultDay.nonMemberPrice),
      closedReason: defaultDay.closedReason,
      bands: defaultDay.bands.map((band) => ({
        ...band,
        memberPrice: Number(band.memberPrice),
        nonMemberPrice: Number(band.nonMemberPrice),
      })),
    };
    return acc;
  }, {} as Record<WeekdayKey, DayPricingPayloadEntry>),
};

/**
 * Parse a numeric text input. Blank or non-numeric input is `null` -- never
 * silently 0 or a default -- so validation can flag it.
 */
function parseNumberInput(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

function isValidClockTime(value: string): boolean {
  const match = /^(\d{2}):(\d{2})$/.exec(value.trim());
  if (!match) return false;
  return Number(match[1]) < 24 && Number(match[2]) < 60;
}

/** Inline validation, keyed "<module>.<field>" (tee time days: "teeTimePricing.<day>.<field>"). */
function validateForm(form: SystemSettingsFormState): FormErrors {
  const errors: FormErrors = validateFeatureFlags(form.featureFlags);

  const requireNumber = (
    key: string,
    value: string,
    rule: { min?: number; max?: number; integer?: boolean },
    label: string,
  ): number | null => {
    const parsed = parseNumberInput(value);
    if (parsed === null) {
      errors[key] = `${label} must be a number.`;
      return null;
    }
    if (rule.integer && !Number.isInteger(parsed)) {
      errors[key] = `${label} must be a whole number.`;
      return null;
    }
    if (rule.min !== undefined && parsed < rule.min) {
      errors[key] = `${label} must be at least ${rule.min}.`;
      return null;
    }
    if (rule.max !== undefined && parsed > rule.max) {
      errors[key] = `${label} must be at most ${rule.max}.`;
      return null;
    }
    return parsed;
  };

  requireNumber("booking.bookingWindowDays", form.booking.bookingWindowDays, { min: 0, integer: true }, "Booking window");
  requireNumber(
    "booking.maxPlayersPerTeeTime",
    form.booking.maxPlayersPerTeeTime,
    { min: 1, integer: true },
    "Max players",
  );

  const maxHandicap = requireNumber("handicap.maxHandicap", form.handicap.maxHandicap, {}, "Maximum handicap");
  const minHandicap = requireNumber("handicap.minHandicap", form.handicap.minHandicap, {}, "Minimum handicap");
  if (maxHandicap !== null && minHandicap !== null && minHandicap > maxHandicap) {
    errors["handicap.minHandicap"] = "Minimum handicap can't be greater than the maximum.";
  }

  requireNumber("payment.greenFeeAmount", form.payment.greenFeeAmount, { min: 0 }, "Green fee");
  if (!form.payment.paymentCurrency.trim()) {
    errors["payment.paymentCurrency"] = "Currency is required.";
  }

  if (!isValidClockTime(form.bookingNudge.defaultTime)) {
    errors["bookingNudge.defaultTime"] = "Use 24-hour HH:MM, e.g. 08:00.";
  }
  requireNumber(
    "bookingNudge.lookaheadDays",
    form.bookingNudge.lookaheadDays,
    { min: 1, max: 60, integer: true },
    "Days",
  );

  for (const kind of REPORT_KINDS) {
    const recipients = splitEmails(form.reports[`${kind.field}Recipients`]);
    const bad = recipients.filter((email) => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email));
    if (bad.length) {
      errors[`reports.${kind.field}Recipients`] = `Not a valid email address: ${bad.join(", ")}`;
    } else if (form.reports[`${kind.field}Enabled`] && !recipients.length) {
      errors[`reports.${kind.field}Recipients`] = "Add at least one email address.";
    }
    if (!isValidClockTime(form.reports[`${kind.field}Time`])) {
      errors[`reports.${kind.field}Time`] = "Use 24-hour HH:MM, e.g. 07:00.";
    }
  }

  const supportEmail = form.support.email.trim();
  if (supportEmail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(supportEmail)) {
    errors["support.email"] = "Enter a valid email address.";
  }
  for (const [field, label] of [["phone", "Phone"], ["whatsapp", "WhatsApp"]] as const) {
    const value = form.support[field].trim();
    if (value && (!/^[0-9+\-\s]+$/.test(value) || !/\d/.test(value))) {
      errors[`support.${field}`] = `${label} can only contain digits, spaces, + and -.`;
    }
  }

  for (const day of WEEKDAYS) {
    const entry = form.teeTimePricing[day.key];
    requireNumber(`teeTimePricing.${day.key}.memberPrice`, entry.memberPrice, { min: 0 }, `${day.label} member price`);
    requireNumber(
      `teeTimePricing.${day.key}.nonMemberPrice`,
      entry.nonMemberPrice,
      { min: 0 },
      `${day.label} non-member price`,
    );
    validateBands(day.key, day.label, entry.bands, errors);
    const cutoff = (entry.bookingClosesAt ?? "").trim();
    if (cutoff && !/^([01]\d|2[0-3]):[0-5]\d$/.test(cutoff)) {
      errors[`teeTimePricing.${day.key}.bookingClosesAt`] = `${day.label} booking cut-off must be a time like 11:50`;
    }
  }

  return errors;
}

/** Mirrors the API: HH:MM, start < end, prices >= 0, no overlaps. Both ends
 *  are inclusive, so bands may not share a boundary minute either. */
function validateBands(
  dayKey: WeekdayKey,
  dayLabel: string,
  bands: PriceBandFormEntry[],
  errors: FormErrors,
) {
  const valid: Array<{ index: number; start: string; end: string }> = [];
  bands.forEach((band, index) => {
    const key = `teeTimePricing.${dayKey}.bands.${index}`;
    const name = `${dayLabel} band ${index + 1}`;
    const startOk = isValidClockTime(band.start);
    const endOk = isValidClockTime(band.end);
    if (!startOk) errors[`${key}.start`] = `${name}: start must be HH:MM (24-hour).`;
    if (!endOk) errors[`${key}.end`] = `${name}: end must be HH:MM (24-hour).`;
    if (startOk && endOk) {
      if (band.start.trim() >= band.end.trim()) {
        errors[`${key}.end`] = `${name}: end must be after start.`;
      } else {
        valid.push({ index, start: band.start.trim(), end: band.end.trim() });
      }
    }
    for (const [field, label] of [
      ["memberPrice", "member price"],
      ["nonMemberPrice", "non-member price"],
    ] as const) {
      const parsed = parseNumberInput(band[field]);
      if (parsed === null) errors[`${key}.${field}`] = `${name}: ${label} must be a number.`;
      else if (parsed < 0) errors[`${key}.${field}`] = `${name}: ${label} must be at least 0.`;
    }
    if (band.label.trim().length > BAND_LABEL_MAX) {
      errors[`${key}.label`] = `${name}: label must be at most ${BAND_LABEL_MAX} characters.`;
    }
  });

  // Weekly bands must not overlap each other, nor last-week-of-month bands
  // each other; a last-week band may overlap a weekly one (it overrides it).
  for (const lastOfMonth of [false, true]) {
    const group = valid
      .filter((v) => bands[v.index].lastOfMonth === lastOfMonth)
      .sort((a, b) => a.start.localeCompare(b.start));
    for (let i = 1; i < group.length; i += 1) {
      const prev = group[i - 1];
      const current = group[i];
      if (current.start <= prev.end) {
        errors[`teeTimePricing.${dayKey}.bands.${current.index}.overlap`] =
          `${dayLabel} band ${current.index + 1} overlaps band ${prev.index + 1} (${prev.start}–${prev.end}; both ends count).`;
      }
    }
  }
}

/**
 * Map a settings save 400 onto form error keys. The API reports a field path
 * in the message (e.g. "tee_time_pricing.thursday.bands[1].end must be ...")
 * or, possibly, a structured `errors` map/list -- accept either.
 */
function extractServerFieldErrors(error: unknown): FormErrors {
  if (!isAxiosError(error) || error.response?.status !== 400) return {};
  const body = error.response.data as Record<string, unknown> | undefined;
  const entries: Array<{ path: string; message: string }> = [];

  const collect = (value: unknown) => {
    if (Array.isArray(value)) {
      for (const item of value) {
        if (!item || typeof item !== "object") continue;
        const record = item as Record<string, unknown>;
        const loc = record.loc ?? record.field ?? record.path;
        const path = Array.isArray(loc) ? loc.join(".") : typeof loc === "string" ? loc : "";
        const message = record.msg ?? record.message;
        if (typeof message === "string") entries.push({ path, message });
      }
    } else if (value && typeof value === "object") {
      for (const [path, message] of Object.entries(value as Record<string, unknown>)) {
        const text = Array.isArray(message) ? message.join(" ") : message;
        if (typeof text === "string") entries.push({ path, message: text });
      }
    }
  };
  collect(body?.errors);
  const nested = body?.error;
  if (nested && typeof nested === "object") collect((nested as Record<string, unknown>).errors);
  if (!entries.length) entries.push({ path: "", message: getErrorMessage(error, "") });

  const result: FormErrors = {};
  for (const { path, message } of entries) {
    if (!message) continue;
    const match = /tee_time_pricing\.(monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:\.bands(?:\[(\d+)\]|\.(\d+))?)?/.exec(
      `${path} ${message}`,
    );
    if (!match) continue;
    const [, day, bracketIndex, dotIndex] = match;
    const index = bracketIndex ?? dotIndex;
    const key =
      index !== undefined
        ? `teeTimePricing.${day}.bands.${index}.server`
        : `teeTimePricing.${day}.server`;
    result[key] = message;
  }
  return result;
}

/** The section holding a form field ("booking.bookingWindowDays"). */
function sectionForErrorKey(key: string | undefined): SectionKey | null {
  const prefix = key?.split(".")[0];
  if (prefix === "general" || prefix === "support" || prefix === "handicap") return "club";
  if (prefix === "booking" || prefix === "bookingNudge") return "booking";
  if (prefix === "teeTimePricing") return "prices";
  if (prefix === "payment" || prefix === "notification") return "payments";
  if (prefix === "appUpdate") return "app";
  if (prefix === "reports") return "reports";
  if (prefix === "featureFlags") return "flags";
  return null;
}

function isConflictError(error: unknown): boolean {
  if (!isAxiosError(error)) return false;
  if (error.response?.status === 409) return true;
  const body = error.response?.data as { status_code?: number; detail?: { status_code?: number } } | undefined;
  return body?.status_code === 409 || body?.detail?.status_code === 409;
}

/** Number from an input already checked by validateForm. */
function validatedNumber(value: string): number {
  const parsed = parseNumberInput(value);
  if (parsed === null) {
    throw new Error(`Unvalidated numeric input: "${value}"`);
  }
  return parsed;
}

/**
 * Only the sections and keys this dialog renders, in the API's snake_case.
 * The server deep-merges them into the stored bundle, so anything else
 * (per-golfer fee overrides, cronjobs, deeplinks, ...) is left untouched.
 * Call only after validateForm() returned no errors.
 */
function buildPatchSections(
  form: SystemSettingsFormState,
): Record<string, Record<string, unknown>> {
  return {
    general: {
      app_name: form.general.appName.trim(),
      support_email: form.general.supportEmail.trim(),
      registration_enabled: form.general.registrationEnabled,
    },
    booking: {
      booking_window_days: validatedNumber(form.booking.bookingWindowDays),
      max_players_per_tee_time: validatedNumber(form.booking.maxPlayersPerTeeTime),
    },
    handicap: {
      max_handicap: validatedNumber(form.handicap.maxHandicap),
      min_handicap: validatedNumber(form.handicap.minHandicap),
    },
    payment: {
      green_fee_amount: validatedNumber(form.payment.greenFeeAmount),
      payment_currency: form.payment.paymentCurrency.trim(),
      enforce_guest_green_fee_before_activation: form.payment.enforceGuestGreenFeeBeforeActivation,
    },
    notification: {
      notification_email_enabled: form.notification.notificationEmailEnabled,
      notification_push_enabled: form.notification.notificationPushEnabled,
      notification_in_app_enabled: form.notification.notificationInAppEnabled,
      payment_notification_emails: form.notification.paymentNotificationEmails
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
    },
    app_update: {
      min_android_version: form.appUpdate.minAndroidVersion.trim(),
      min_ios_version: form.appUpdate.minIosVersion.trim(),
      android_store_url: form.appUpdate.androidStoreUrl.trim(),
      ios_store_url: form.appUpdate.iosStoreUrl.trim(),
      message: form.appUpdate.message.trim(),
      force_ota_updates: form.appUpdate.forceOtaUpdates,
    },
    feature_flags: featureFlagsPayload(form.featureFlags),
    support: {
      email: form.support.email.trim(),
      phone: form.support.phone.trim(),
      whatsapp: form.support.whatsapp.trim(),
    },
    reports: {
      financial_enabled: form.reports.financialEnabled,
      financial_recipients: splitEmails(form.reports.financialRecipients),
      financial_time: form.reports.financialTime.trim(),
      app_stats_enabled: form.reports.appStatsEnabled,
      app_stats_recipients: splitEmails(form.reports.appStatsRecipients),
      app_stats_time: form.reports.appStatsTime.trim(),
    },
    booking_nudge: {
      enabled_globally: form.bookingNudge.enabledGlobally,
      default_time: form.bookingNudge.defaultTime.trim(),
      lookahead_days: validatedNumber(form.bookingNudge.lookaheadDays),
    },
    tee_time_pricing: WEEKDAYS.reduce<Record<string, unknown>>((acc, day) => {
      const entry = form.teeTimePricing[day.key];
      acc[day.key] = {
        is_open: entry.isOpen,
        member_price: validatedNumber(entry.memberPrice),
        non_member_price: validatedNumber(entry.nonMemberPrice),
        closed_reason: entry.closedReason.trim() || DEFAULT_CLOSED_REASON,
        booking_closes_at: (entry.bookingClosesAt ?? "").trim(),
        bands: entry.bands.map((band) => ({
          start: band.start.trim(),
          end: band.end.trim(),
          member_price: validatedNumber(band.memberPrice),
          non_member_price: validatedNumber(band.nonMemberPrice),
          label: band.label.trim(),
          women_only: band.womenOnly,
          last_of_month: band.lastOfMonth,
        })),
      };
      return acc;
    }, {}),
  };
}

function splitEmails(value: string): string[] {
  return value
    .split(/[,\s;]+/)
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
}

function normalizeReports(value: unknown): ReportsPayload {
  const source = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const time = (raw: unknown) => {
    const t = safelyReadString(raw, "07:00");
    return /^\d{2}:\d{2}$/.test(t) ? t : "07:00";
  };
  const emails = (raw: unknown) => (Array.isArray(raw) ? raw.map((e) => String(e).trim()).filter(Boolean) : []);
  return {
    financialEnabled: readBool(source.financial_enabled, false),
    financialRecipients: emails(source.financial_recipients),
    financialTime: time(source.financial_time),
    appStatsEnabled: readBool(source.app_stats_enabled, false),
    appStatsRecipients: emails(source.app_stats_recipients),
    appStatsTime: time(source.app_stats_time),
  };
}

function normalizeBookingNudge(value: unknown): BookingNudgePayload {
  const source = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const defaultTime = safelyReadString(source.default_time ?? source.defaultTime, DEFAULT_FORM.bookingNudge.defaultTime);
  return {
    enabledGlobally: readBool(source.enabled_globally ?? source.enabledGlobally, DEFAULT_FORM.bookingNudge.enabledGlobally),
    defaultTime: /^\d{2}:\d{2}$/.test(defaultTime) ? defaultTime : DEFAULT_FORM.bookingNudge.defaultTime,
    lookaheadDays: safelyReadNumber(
      source.lookahead_days ?? source.lookaheadDays,
      Number(DEFAULT_FORM.bookingNudge.lookaheadDays),
    ),
  };
}

function normalizeSupport(value: unknown): SupportContactsState {
  const source = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  return {
    email: safelyReadString(source.email, ""),
    phone: safelyReadString(source.phone, ""),
    whatsapp: safelyReadString(source.whatsapp, ""),
  };
}

function normalizeAppUpdate(value: unknown): AppUpdateSettingsState {
  const defaults = DEFAULT_FORM.appUpdate;
  if (!value || typeof value !== "object") return { ...defaults };
  const source = value as Record<string, unknown>;
  return {
    minAndroidVersion: safelyReadString(source.min_android_version ?? source.minAndroidVersion, defaults.minAndroidVersion),
    minIosVersion: safelyReadString(source.min_ios_version ?? source.minIosVersion, defaults.minIosVersion),
    androidStoreUrl:
      safelyReadString(source.android_store_url ?? source.androidStoreUrl, "") || defaults.androidStoreUrl,
    iosStoreUrl: safelyReadString(source.ios_store_url ?? source.iosStoreUrl, defaults.iosStoreUrl),
    message: safelyReadString(source.message, defaults.message),
    forceOtaUpdates: readBool(source.force_ota_updates ?? source.forceOtaUpdates, defaults.forceOtaUpdates),
  };
}

function normalizeGeneral(value: unknown): SystemSettingsPayload["general"] {
  if (!value || typeof value !== "object") return DEFAULT_PAYLOAD.general;
  const source = value as Record<string, unknown>;
  return {
    appName: safelyReadString(
      source.app_name ?? source.appName,
      DEFAULT_PAYLOAD.general.appName,
    ),
    supportEmail: safelyReadString(
      source.support_email ?? source.supportEmail,
      DEFAULT_PAYLOAD.general.supportEmail,
    ),
    registrationEnabled: readBool(source.registration_enabled ?? source.registrationEnabled, DEFAULT_PAYLOAD.general.registrationEnabled),
  };
}

function normalizeBooking(value: unknown): SystemSettingsPayload["booking"] {
  if (!value || typeof value !== "object") return DEFAULT_PAYLOAD.booking;
  const source = value as Record<string, unknown>;
  return {
    bookingWindowDays: safelyReadNumber(
      source.booking_window_days ?? source.bookingWindowDays,
      DEFAULT_PAYLOAD.booking.bookingWindowDays,
    ),
    maxPlayersPerTeeTime: safelyReadNumber(
      source.max_players_per_tee_time ?? source.maxPlayersPerTeeTime,
      DEFAULT_PAYLOAD.booking.maxPlayersPerTeeTime,
    ),
  };
}

function normalizeHandicap(value: unknown): SystemSettingsPayload["handicap"] {
  if (!value || typeof value !== "object") return DEFAULT_PAYLOAD.handicap;
  const source = value as Record<string, unknown>;
  return {
    maxHandicap: safelyReadNumber(
      source.max_handicap ?? source.maxHandicap,
      DEFAULT_PAYLOAD.handicap.maxHandicap,
    ),
    minHandicap: safelyReadNumber(
      source.min_handicap ?? source.minHandicap,
      DEFAULT_PAYLOAD.handicap.minHandicap,
    ),
  };
}

function normalizePayment(value: unknown): SystemSettingsPayload["payment"] {
  if (!value || typeof value !== "object") return DEFAULT_PAYLOAD.payment;
  const source = value as Record<string, unknown>;
  return {
    greenFeeAmount: safelyReadNumber(
      source.green_fee_amount ?? source.greenFeeAmount,
      DEFAULT_PAYLOAD.payment.greenFeeAmount,
    ),
    paymentCurrency: safelyReadString(
      source.payment_currency ?? source.paymentCurrency,
      DEFAULT_PAYLOAD.payment.paymentCurrency,
    ),
    enforceGuestGreenFeeBeforeActivation: readBool(source.enforce_guest_green_fee_before_activation ?? source.enforceGuestGreenFeeBeforeActivation, DEFAULT_PAYLOAD.payment.enforceGuestGreenFeeBeforeActivation),
  };
}

function normalizeNotification(value: unknown): SystemSettingsPayload["notification"] {
  if (!value || typeof value !== "object") return DEFAULT_PAYLOAD.notification;
  const source = value as Record<string, unknown>;
  return {
    notificationEmailEnabled: readBool(source.notification_email_enabled ?? source.notificationEmailEnabled, DEFAULT_PAYLOAD.notification.notificationEmailEnabled),
    notificationPushEnabled: readBool(source.notification_push_enabled ?? source.notificationPushEnabled, DEFAULT_PAYLOAD.notification.notificationPushEnabled),
    notificationInAppEnabled: readBool(source.notification_in_app_enabled ?? source.notificationInAppEnabled, DEFAULT_PAYLOAD.notification.notificationInAppEnabled),
    paymentNotificationEmails: safelyReadStringList(
      source.payment_notification_emails ?? source.paymentNotificationEmails,
      DEFAULT_PAYLOAD.notification.paymentNotificationEmails,
    ),
  };
}

function normalizeTeeTimeDayPricing(value: unknown): SystemSettingsPayload["teeTimePricing"] {
  const source = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  return WEEKDAYS.reduce((acc, day) => {
    const defaultDay = DEFAULT_PAYLOAD.teeTimePricing[day.key];
    const dayValue = source[day.key];
    const daySource = (dayValue && typeof dayValue === "object" ? dayValue : {}) as Record<
      string,
      unknown
    >;
    acc[day.key] = {
      isOpen: readBool(daySource.is_open ?? daySource.isOpen, defaultDay.isOpen),
      memberPrice: safelyReadNumber(
        daySource.member_price ?? daySource.memberPrice,
        defaultDay.memberPrice,
      ),
      nonMemberPrice: safelyReadNumber(
        daySource.non_member_price ?? daySource.nonMemberPrice,
        defaultDay.nonMemberPrice,
      ),
      closedReason:
        String(daySource.closed_reason ?? daySource.closedReason ?? "").trim() ||
        defaultDay.closedReason,
      bookingClosesAt: String(daySource.booking_closes_at ?? daySource.bookingClosesAt ?? "").trim().slice(0, 5),
      // A day with no stored `bands` key gets the default bands (Thursday's
      // Ladies' morning) -- the same default the API applies.
      bands: Array.isArray(daySource.bands)
        ? daySource.bands.map(normalizePriceBand).filter((band): band is PriceBandPayload => band !== null)
        : defaultDay.bands.map((band) => ({ ...band })),
    };
    return acc;
  }, {} as Record<WeekdayKey, DayPricingPayloadEntry>);
}

function normalizePriceBand(value: unknown): PriceBandPayload | null {
  if (!value || typeof value !== "object") return null;
  const source = value as Record<string, unknown>;
  const toClock = (raw: unknown) => safelyReadString(raw, "").trim().slice(0, 5);
  return {
    start: toClock(source.start ?? source.start_time ?? source.startTime),
    end: toClock(source.end ?? source.end_time ?? source.endTime),
    memberPrice: safelyReadNumber(source.member_price ?? source.memberPrice, 0),
    nonMemberPrice: safelyReadNumber(source.non_member_price ?? source.nonMemberPrice, 0),
    label: safelyReadString(source.label, ""),
    womenOnly: readBool(source.women_only ?? source.womenOnly, false),
    lastOfMonth: readBool(source.last_of_month ?? source.lastOfMonth, false),
  };
}

function safelyReadNumber(value: unknown, fallback: number): number {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
  }
  return fallback;
}

function safelyReadString(value: unknown, fallback: string): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return fallback;
}

function safelyReadStringList(value: unknown, fallback: string[]): string[] {
  if (Array.isArray(value)) {
    return value.map((item) => String(item)).map((item) => item.trim()).filter(Boolean);
  }
  if (typeof value === "string") {
    const parsed = value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    return parsed.length ? parsed : fallback;
  }
  return fallback;
}

/** Stored booleans may arrive as strings; "false" must read as false. */
function readBool(value: unknown, fallback: boolean): boolean {
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return value !== 0;
  if (typeof value === "string") {
    const normalized = value.trim().toLowerCase();
    if (["true", "1", "yes", "on"].includes(normalized)) return true;
    if (["false", "0", "no", "off"].includes(normalized)) return false;
  }
  return fallback;
}
