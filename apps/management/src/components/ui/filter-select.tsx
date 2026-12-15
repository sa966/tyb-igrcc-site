import { FilterMenu } from "@/components/ops/page-kit";

export type FilterSelectProps = {
  label: string;
  value: string;
  defaultValue?: string;
  onChange: (value: string) => void;
  options: Array<{ label: string; value: string }>;
};

/** A labeled filter, drawn as the admin's "Label: Value ▾" menu. */
export function FilterSelect(props: FilterSelectProps) {
  return <FilterMenu {...props} />;
}
