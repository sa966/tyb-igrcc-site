"use client";

import { useEffect, useId, useState, type ChangeEvent } from "react";
import { ImagePlus, UserPlus, X } from "lucide-react";

import type { MemberChangeFields } from "@/api/schemas/membership.schema";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { FormField, SelectField } from "@/components/ui/form-fields";
import {
  usePublicPlans,
  useSubmitJoinRequest,
  useSubmitMemberAdditions,
  useSubmitMemberChangeRequest,
} from "@/hooks/api/use-memberships";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

const GENDER_OPTIONS = [
  { label: "Male", value: "male" },
  { label: "Female", value: "female" },
];
const FAMILY_RELATIONSHIPS = ["Spouse", "Child", "Parent", "Sibling", "Other"].map((r) => ({ label: r, value: r }));
const CORPORATE_ROLES = ["Director", "Manager", "Staff", "Nominee", "Other"].map((r) => ({ label: r, value: r }));
const TITLES = ["Mr", "Mrs", "Ms", "Miss", "Dr", "Prof", "Engr", "Chief", "Alhaji", "Alhaja", "Hon", "Rev"];
const OTHER_TITLE = "Other";
const TITLE_OPTIONS = [...TITLES, OTHER_TITLE].map((t) => ({ label: t, value: t }));
const PHOTO_TYPES = "image/jpeg,image/png,image/webp";
const PHOTO_MAX_BYTES = 5 * 1024 * 1024;

function PhotoField({ file, onChange, currentUrl }: { file: File | null; onChange: (file: File | null) => void; currentUrl?: string | null }) {
  const inputId = useId();
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) return setPreview(null);
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    const next = event.target.files?.[0] ?? null;
    event.target.value = "";
    if (next && next.size > PHOTO_MAX_BYTES) return setError("Choose a photo of 5 MB or less.");
    setError("");
    onChange(next);
  };

  const shown = preview ?? currentUrl ?? null;
  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs font-semibold text-foreground">
        Photo <span className="font-normal text-muted-foreground">(optional)</span>
      </span>
      <div className="flex items-center gap-3">
        <div className="relative size-14 shrink-0 overflow-hidden rounded-full border border-border bg-muted">
          {shown ? (
            // eslint-disable-next-line @next/next/no-img-element -- local blob preview
            <img src={shown} alt="" className="size-full object-cover" />
          ) : (
            <ImagePlus className="absolute inset-0 m-auto size-5 text-muted-foreground" />
          )}
        </div>
        <label
          htmlFor={inputId}
          className="cursor-pointer rounded-md border border-border px-3 py-1.5 text-sm text-foreground transition-colors hover:bg-muted"
        >
          {file ? "Choose another" : shown ? "Change photo" : "Add a photo"}
        </label>
        {file ? (
          <button
            type="button"
            onClick={() => onChange(null)}
            className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Remove chosen photo"
          >
            <X className="size-4" />
          </button>
        ) : null}
        <input id={inputId} type="file" accept={PHOTO_TYPES} onChange={pick} className="sr-only" />
      </div>
      {error ? <span className="text-[11px] text-destructive">{error}</span> : null}
    </div>
  );
}

/** Title as a dropdown; picking "Other" opens a free-text input for titles not on the list. */
function TitleField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const isPreset = TITLES.includes(value);
  const [isOther, setIsOther] = useState(() => Boolean(value) && !isPreset);
  const selected = isOther ? OTHER_TITLE : isPreset ? value : "";
  return (
    <div className="flex flex-col gap-2">
      <SelectField
        label="Title"
        value={selected}
        onChange={(next) => {
          if (next === OTHER_TITLE) {
            setIsOther(true);
            if (isPreset) onChange("");
          } else {
            setIsOther(false);
            onChange(next);
          }
        }}
        options={TITLE_OPTIONS}
        placeholder="Choose your title"
        enableSearch={false}
        triggerClassName="w-full"
      />
      {isOther ? (
        <FormField label="Other title" value={value} onChange={(e) => onChange(e.target.value)} placeholder="Enter your title" />
      ) : null}
    </div>
  );
}

const FIELD_LABELS: Record<keyof MemberChangeFields, string> = {
  title: "title",
  firstName: "first name",
  middleName: "middle name",
  lastName: "surname",
  dateOfBirth: "date of birth",
  gender: "gender",
  handicap: "handicap",
  joinedDate: "date joined",
  relationship: "relationship",
  membershipPlanId: "membership plan",
};
const PROFILE_REQUIRED: Array<keyof MemberChangeFields> = ["firstName", "lastName", "dateOfBirth"];
const JOIN_REQUIRED: Array<keyof MemberChangeFields> = [...PROFILE_REQUIRED, "membershipPlanId"];
const PERSON_REQUIRED = PROFILE_REQUIRED;
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;
const PHONE_RE = /^\+?\d{7,15}$/;

/** Names, date of birth and email are compulsory; returns what's still missing or wrong, or "". */
function checkForm(fields: MemberChangeFields, required: Array<keyof MemberChangeFields>, email: string, phone: string) {
  const missing = required.filter((key) => !(fields[key] ?? "").trim()).map((key) => FIELD_LABELS[key]);
  if (missing.length) return `Fill in: ${missing.join(", ")}.`;
  if (!EMAIL_RE.test(email.trim())) return "Enter a valid email address.";
  const digits = phone.replace(/[\s()-]/g, "");
  if (digits && !PHONE_RE.test(digits)) return "Enter a valid phone number.";
  return "";
}

function ContactFields({ email, phone, onEmail, onPhone }: { email: string; phone: string; onEmail: (v: string) => void; onPhone: (v: string) => void }) {
  return (
    <div className="flex flex-col gap-2 border-t border-border pt-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Your email" type="email" value={email} onChange={(e) => onEmail(e.target.value)} required />
        <FormField label="Your phone" type="tel" value={phone} onChange={(e) => onPhone(e.target.value)} placeholder="+234…" />
      </div>
      <span className="text-[11px] text-muted-foreground">
        Kept by the club with this change so they can reach you. Not shown publicly.
      </span>
    </div>
  );
}

type FieldsProps = {
  fields: MemberChangeFields;
  setFields: (update: (prev: MemberChangeFields) => MemberChangeFields) => void;
};

/** A member's details: used to edit them and to ask to join. */
function DetailFields({ fields, setFields }: FieldsProps) {
  const set = (key: keyof MemberChangeFields) => (event: ChangeEvent<HTMLInputElement>) =>
    setFields((prev) => ({ ...prev, [key]: event.target.value }));
  return (
    <>
      <div className="grid items-start gap-4 sm:grid-cols-[10rem_1fr]">
        <TitleField value={fields.title ?? ""} onChange={(value) => setFields((prev) => ({ ...prev, title: value }))} />
        <FormField label="First name" value={fields.firstName ?? ""} onChange={set("firstName")} required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Middle name" value={fields.middleName ?? ""} onChange={set("middleName")} />
        <FormField label="Surname" value={fields.lastName ?? ""} onChange={set("lastName")} required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          label="Date of birth"
          type="date"
          value={fields.dateOfBirth ?? ""}
          onChange={set("dateOfBirth")}
          helperText="Not shown publicly."
          required
        />
        <SelectField
          label="Gender"
          value={fields.gender ?? ""}
          onChange={(value) => setFields((prev) => ({ ...prev, gender: value as MemberChangeFields["gender"] }))}
          options={GENDER_OPTIONS}
          enableSearch={false}
          triggerClassName="w-full"
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Handicap" type="number" value={fields.handicap ?? ""} onChange={set("handicap")} />
        <FormField label="Date joined" type="date" value={fields.joinedDate ?? ""} onChange={set("joinedDate")} />
      </div>
    </>
  );
}

function PlanField({ value, onChange, excludeId }: { value: string; onChange: (id: string) => void; excludeId?: string }) {
  const plans = usePublicPlans();
  const options = (plans.data ?? [])
    .filter((plan) => plan.id !== excludeId)
    .map((plan) => ({ label: plan.planName, value: plan.id }));
  return (
    <SelectField
      label="Membership plan"
      required
      value={value}
      onChange={onChange}
      options={options}
      placeholder={plans.isPending ? "Loading plans…" : "Select"}
      enableSearch={false}
      triggerClassName="w-full"
    />
  );
}

type DialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  publicId: string;
};

type EditDetailsDialogProps = DialogProps & {
  current: MemberChangeFields;
  currentPhotoUrl?: string | null;
};

/** A member updates their own details; saved straight away. */
export function EditDetailsDialog({ open, onOpenChange, publicId, current, currentPhotoUrl }: EditDetailsDialogProps) {
  const submit = useSubmitMemberChangeRequest();
  const [fields, setFields] = useState<MemberChangeFields>(current);
  const [photo, setPhoto] = useState<File | null>(null);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setFields(current);
    setPhoto(null);
    setEmail("");
    setPhone("");
    setError("");
    // Reset only when the dialog opens, not on every refetch of the card.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const onSubmit = () => {
    const problem = checkForm(fields, PROFILE_REQUIRED, email, phone);
    if (problem) return setError(problem);
    setError("");
    submit.mutate(
      { publicId, kind: "profile", fields, photo, email, phone },
      {
        onSuccess: () => {
          onOpenChange(false);
          toast.success("Sent for review", { description: "The club will check your changes before they're applied." });
        },
        onError: (e) => setError(getErrorMessage(e, "Couldn't save your details. Please try again.")),
      },
    );
  };

  return (
    <AppFormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Edit your details"
      description="Fields marked * are required. The club checks your changes before they're applied."
      onSubmit={onSubmit}
      submitLabel="Send for review"
      isSubmitting={submit.isPending}
      footerNote={error ? <span className="text-destructive">{error}</span> : undefined}
    >
      <PhotoField file={photo} onChange={setPhoto} currentUrl={currentPhotoUrl} />
      <DetailFields fields={fields} setFields={setFields} />
      <ContactFields email={email} phone={phone} onEmail={setEmail} onPhone={setPhone} />
    </AppFormDialog>
  );
}

type PersonDraft = { key: number; fields: MemberChangeFields; photo: File | null };

let personKey = 0;
const blankPerson = (): PersonDraft => ({ key: personKey++, fields: {}, photo: null });

type PersonFieldsProps = {
  person: PersonDraft;
  isFamily: boolean;
  onChange: (update: Partial<Omit<PersonDraft, "key">>) => void;
};

/** One person being added to a family / corporate membership. */
function PersonFields({ person, isFamily, onChange }: PersonFieldsProps) {
  const { fields } = person;
  const setField = (key: keyof MemberChangeFields, value: string) => onChange({ fields: { ...fields, [key]: value } });
  const set = (key: keyof MemberChangeFields) => (event: ChangeEvent<HTMLInputElement>) => setField(key, event.target.value);
  return (
    <>
      <PhotoField file={person.photo} onChange={(photo) => onChange({ photo })} />
      <div className="grid items-start gap-4 sm:grid-cols-[10rem_1fr]">
        <TitleField value={fields.title ?? ""} onChange={(value) => setField("title", value)} />
        <FormField label="First name" value={fields.firstName ?? ""} onChange={set("firstName")} required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Middle name" value={fields.middleName ?? ""} onChange={set("middleName")} />
        <FormField label="Surname" value={fields.lastName ?? ""} onChange={set("lastName")} required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label={isFamily ? "Relationship to you" : "Role"}
          value={fields.relationship ?? ""}
          onChange={(value) => setField("relationship", value)}
          options={isFamily ? FAMILY_RELATIONSHIPS : CORPORATE_ROLES}
          enableSearch={false}
          triggerClassName="w-full"
        />
        <SelectField
          label="Gender"
          value={fields.gender ?? ""}
          onChange={(value) => setField("gender", value)}
          options={GENDER_OPTIONS}
          enableSearch={false}
          triggerClassName="w-full"
        />
      </div>
      <FormField label="Date of birth" type="date" value={fields.dateOfBirth ?? ""} onChange={set("dateOfBirth")} helperText="Not shown publicly." required />
    </>
  );
}

type AddMemberDialogProps = DialogProps & {
  planType: "family" | "corporate";
  /** How many more people can wait for the club's review right now. */
  maxPeople: number;
};

/** The main member of a family / corporate membership adds the people it covers, several at once; the club verifies each first. */
export function AddMemberDialog({ open, onOpenChange, publicId, planType, maxPeople }: AddMemberDialogProps) {
  const submit = useSubmitMemberAdditions();
  const isFamily = planType === "family";
  const [people, setPeople] = useState<PersonDraft[]>(() => [blankPerson()]);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setPeople([blankPerson()]);
    setEmail("");
    setPhone("");
    setError("");
  }, [open, isFamily]);

  const update = (key: number, change: Partial<Omit<PersonDraft, "key">>) =>
    setPeople((prev) => prev.map((person) => (person.key === key ? { ...person, ...change } : person)));
  const remove = (key: number) => setPeople((prev) => prev.filter((person) => person.key !== key));
  const canAddAnother = people.length < maxPeople;
  const several = people.length > 1;

  const onSubmit = () => {
    for (const [index, person] of people.entries()) {
      const problem = checkForm(person.fields, PERSON_REQUIRED, email, phone);
      if (problem) return setError(several ? `Person ${index + 1}: ${problem}` : problem);
    }
    setError("");
    submit.mutate(
      { publicId, people: people.map(({ fields, photo }) => ({ fields, photo })), email, phone },
      {
        onSuccess: () => {
          onOpenChange(false);
          const who = several ? `these ${people.length} people` : people[0].fields.firstName?.trim();
          toast.success("Sent for review", {
            description: `The club will verify ${who} before adding them to your membership and issuing their Membership ID${several ? "s" : ""}.`,
          });
        },
        onError: (e) => setError(getErrorMessage(e, "Couldn't send this. Please try again.")),
      },
    );
  };

  return (
    <AppFormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={isFamily ? "Add family members" : "Add colleagues"}
      description="Fields marked * are required. The club verifies each person before they're added to your membership."
      onSubmit={onSubmit}
      submitLabel={several ? `Send ${people.length} for review` : "Send for review"}
      isSubmitting={submit.isPending}
      size="lg"
      footerNote={error ? <span className="text-destructive">{error}</span> : undefined}
    >
      {people.map((person, index) => (
        <fieldset key={person.key} className={cn("flex flex-col gap-4", index > 0 && "border-t border-border pt-4")}>
          {several ? (
            <legend className="flex w-full items-center justify-between text-sm font-semibold text-foreground">
              Person {index + 1}
              <button
                type="button"
                onClick={() => remove(person.key)}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-normal text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <X className="size-3.5" />
                Remove
              </button>
            </legend>
          ) : null}
          <PersonFields person={person} isFamily={isFamily} onChange={(change) => update(person.key, change)} />
        </fieldset>
      ))}
      <div className="flex flex-col gap-1">
        <button
          type="button"
          onClick={() => setPeople((prev) => [...prev, blankPerson()])}
          disabled={!canAddAnother}
          className="inline-flex w-fit items-center gap-1.5 rounded-md border border-dashed border-border px-3 py-1.5 text-sm text-foreground transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
        >
          <UserPlus className="size-4" />
          {isFamily ? "Add another family member" : "Add another colleague"}
        </button>
        {!canAddAnother ? (
          <span className="text-[11px] text-muted-foreground">
            {maxPeople === 1 ? "One person" : `Up to ${maxPeople} people`} can wait for the club&apos;s review at a time.
          </span>
        ) : null}
      </div>
      <ContactFields email={email} phone={phone} onEmail={setEmail} onPhone={setPhone} />
    </AppFormDialog>
  );
}

/** Someone who can't find themselves asks to be added; the club verifies first. */
export function JoinDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const submit = useSubmitJoinRequest();
  const [fields, setFields] = useState<MemberChangeFields>({});
  const [photo, setPhoto] = useState<File | null>(null);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setFields({});
    setPhoto(null);
    setEmail("");
    setPhone("");
    setError("");
  }, [open]);

  const onSubmit = () => {
    const problem = checkForm(fields, JOIN_REQUIRED, email, phone);
    if (problem) return setError(problem);
    setError("");
    submit.mutate(
      { fields, photo, email, phone },
      {
        onSuccess: () => {
          onOpenChange(false);
          toast.success("Sent for review", {
            description: "The club will verify your details and add you to the repository with your Membership ID.",
          });
        },
        onError: (e) => setError(getErrorMessage(e, "Couldn't send this. Please try again.")),
      },
    );
  };

  return (
    <AppFormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Ask to be added"
      description="Fields marked * are required. The club verifies your details before you appear here."
      onSubmit={onSubmit}
      submitLabel="Send for review"
      isSubmitting={submit.isPending}
      footerNote={error ? <span className="text-destructive">{error}</span> : undefined}
    >
      <PhotoField file={photo} onChange={setPhoto} />
      <DetailFields fields={fields} setFields={setFields} />
      <PlanField
        value={fields.membershipPlanId ?? ""}
        onChange={(id) => setFields((prev) => ({ ...prev, membershipPlanId: id }))}
      />
      <ContactFields email={email} phone={phone} onEmail={setEmail} onPhone={setPhone} />
    </AppFormDialog>
  );
}

type PlanDialogProps = DialogProps & { currentPlanName?: string | null };

/** A member says their plan is wrong; the club checks before changing it. */
export function PlanDialog({ open, onOpenChange, publicId, currentPlanName }: PlanDialogProps) {
  const submit = useSubmitMemberChangeRequest();
  const [planId, setPlanId] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setPlanId("");
    setEmail("");
    setPhone("");
    setError("");
  }, [open]);

  const onSubmit = () => {
    const problem = checkForm({ membershipPlanId: planId }, ["membershipPlanId"], email, phone);
    if (problem) return setError(problem);
    setError("");
    submit.mutate(
      { publicId, kind: "plan", fields: { membershipPlanId: planId }, email, phone },
      {
        onSuccess: () => {
          onOpenChange(false);
          toast.success("Sent for review", { description: "The club will check your plan and update it once confirmed." });
        },
        onError: (e) => setError(getErrorMessage(e, "Couldn't send this. Please try again.")),
      },
    );
  };

  return (
    <AppFormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Correct your plan"
      description={`On record: ${currentPlanName ?? "no plan"}. The club checks the change before it's made.`}
      onSubmit={onSubmit}
      submitLabel="Send for review"
      isSubmitting={submit.isPending}
      footerNote={error ? <span className="text-destructive">{error}</span> : undefined}
    >
      <PlanField value={planId} onChange={setPlanId} />
      <ContactFields email={email} phone={phone} onEmail={setEmail} onPhone={setPhone} />
    </AppFormDialog>
  );
}

