/**
 * What the plans offer, as shown on the public pricing page.
 *
 * Only things the app really enforces are listed (see backend
 * core/plan_limits.py). If a number changes there, change it here.
 * Whether a paid plan can be bought is decided by the server
 * (/billing/config), not here.
 */

export type PlanCard = {
  id: "free" | "starter" | "plus" | "pro" | "extra";
  /** The plan name the server stores (the "Extra" plan is sold as "Studio"). */
  planType: "Free" | "Starter" | "Plus" | "Pro" | "Extra";
  name: string;
  price: string;
  per: string;
  tagline: string;
  features: string[];
  highlight?: boolean;
  /** Paid plans: US dollars a month and a year, to show both prices. */
  monthlyUsd?: number;
  yearlyUsd?: number;
};

/** "23%": how much cheaper a year is than twelve months. */
export function yearlySavingPercent(plan: PlanCard): number | null {
  if (!plan.monthlyUsd || !plan.yearlyUsd) return null;
  const saving = 1 - plan.yearlyUsd / (plan.monthlyUsd * 12);
  return saving > 0 ? Math.round(saving * 100) : null;
}

const SOURCE_LINE = "See exactly where each match was found, with a link";
const REPORT_LINE =
  "Step-by-step guide and copyable letters for reporting a copy";

export const PLANS: PlanCard[] = [
  {
    id: "free",
    planType: "Free",
    name: "Free",
    price: "$0",
    per: "no card needed",
    tagline: "Try it on your own work.",
    features: [
      "Automatic monitoring for up to 3 artworks, weekly or monthly",
      "10 hand-started Standard scans a month, on any artwork",
      "5 Deep scan credits when you sign up (once), for any artwork",
      "See that a match exists and how strong it is; paid plans show where it was found",
    ],
  },
  {
    id: "starter",
    planType: "Starter",
    name: "Starter",
    price: "$4.99",
    per: "per month",
    monthlyUsd: 4.99,
    yearlyUsd: 49,
    tagline: "For the few artworks you care about most.",
    features: [
      "Automatic monitoring for up to 10 artworks, weekly or monthly",
      "20 hand-started Standard scans a month, on any artwork",
      "15 Deep scan credits every month",
      SOURCE_LINE,
      REPORT_LINE,
    ],
  },
  {
    id: "plus",
    planType: "Plus",
    name: "Plus",
    price: "$9.99",
    per: "per month",
    monthlyUsd: 9.99,
    yearlyUsd: 99,
    tagline: "For a growing portfolio.",
    features: [
      "Automatic monitoring for up to 20 artworks, weekly or monthly",
      "30 hand-started Standard scans a month, on any artwork",
      "30 Deep scan credits every month",
      SOURCE_LINE,
      REPORT_LINE,
    ],
  },
  {
    id: "pro",
    planType: "Pro",
    name: "Pro",
    price: "$12.99",
    per: "per month",
    monthlyUsd: 12.99,
    yearlyUsd: 120,
    tagline: "For artists who sell their work.",
    highlight: true,
    features: [
      "Automatic monitoring for up to 30 artworks, weekly or monthly",
      "45 hand-started Standard scans a month, on any artwork",
      "60 Deep scan credits every month",
      SOURCE_LINE,
      REPORT_LINE,
    ],
  },
  {
    id: "extra",
    planType: "Extra",
    name: "Studio",
    price: "$29.99",
    per: "per month",
    monthlyUsd: 29.99,
    yearlyUsd: 240,
    tagline: "For large catalogues and studios.",
    features: [
      "Automatic monitoring for up to 70 artworks, daily, weekly or monthly",
      "100 hand-started Standard scans a month, on any artwork",
      "150 Deep scan credits every month",
      SOURCE_LINE,
      REPORT_LINE,
    ],
  },
];

/** The name customers see for a stored plan name ("Extra" is sold as "Studio"). */
export function planLabel(planType: string): string {
  return PLANS.find((plan) => plan.planType === planType)?.name ?? planType;
}

export const PRICING_NOTE =
  "Prices are in US dollars; taxes such as VAT are added at checkout where they apply. Nothing is charged until you confirm in the payment window.";
