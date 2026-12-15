export const MEMBERSHIP_PLAN_FIELDS = [
  'plansEyebrow',
  'plansHeading',
  'plansNote',
  'plansEmpty',
  'previewPlans',
  'previewPlansNote',
  'previewFormNote',
];

const HOME_SECTION_ORDER = [
  'hero',
  'tribute',
  'story',
  'course',
  'land',
  'membership',
  'impact',
  'gallery',
  'caddies',
  'app',
  'finale',
  'seo',
];

export function getPageEditorSections(pageKey: string, obj: Record<string, unknown>, omit: string[] = []) {
  const all = Object.keys(obj).filter((key) => !omit.includes(key));
  const isObject = (key: string) => obj[key] !== null && typeof obj[key] === 'object';
  const isMembershipPlanField = (key: string) => pageKey === 'membership' && MEMBERSHIP_PLAN_FIELDS.includes(key);
  const scalars = all.filter((key) => !isObject(key) && !isMembershipPlanField(key));
  const objectKeys = all.filter((key) => isObject(key) && !isMembershipPlanField(key));
  const orderedObjectKeys = pageKey === 'home'
    ? [
        ...HOME_SECTION_ORDER.filter((key) => objectKeys.includes(key)),
        ...objectKeys.filter((key) => !HOME_SECTION_ORDER.includes(key)),
      ]
    : objectKeys.sort((a, b) => (a === 'seo' ? 1 : b === 'seo' ? -1 : 0));

  return {
    keys: [
      ...(scalars.length ? ['__text'] : []),
      ...(pageKey === 'membership' ? ['__plans'] : []),
      ...orderedObjectKeys,
    ],
    scalars,
  };
}

export function pageSectionLabel(key: string) {
  return key === '__text'
    ? 'Text and settings'
    : key === '__plans'
      ? 'Plans'
      : key === 'seo'
        ? 'Search and sharing'
      : key === 'tribute'
        ? 'Life Patron and officers'
        : key.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/^./, (character) => character.toUpperCase());
}
