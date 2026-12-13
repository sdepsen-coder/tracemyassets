import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, LegalSection } from "@/components/legal/LegalPage";
import { CreditPacks } from "@/components/billing/CreditPacks";
import { PlanCards } from "@/components/pricing/PlanCards";
import { PRICING_NOTE } from "@/lib/plans";
import { CONTACT_EMAIL, SITE_NAME } from "@/lib/site";

export const metadata: Metadata = {
  title: `Pricing — ${SITE_NAME}`,
  description: `Free, Starter, Plus, Pro and Studio plans for ${SITE_NAME}: how many artworks, scans and Deep scan credits each includes.`,
  alternates: { canonical: "/pricing" },
};

const QUESTIONS: Array<{ question: string; answer: string }> = [
  {
    question: "Can I use it for free?",
    answer:
      "Yes. The Free plan needs no card. You can upload your artworks and start 10 Standard scans a month yourself, on any of them. Automatic monitoring covers up to 3 artworks at a time; the Deep scan credits can be used on any artwork too.",
  },
  {
    question: "When can I upgrade?",
    answer:
      "Create a free account, then choose Starter, Plus, Pro or Studio on this page. Nothing is charged until you confirm in the payment window.",
  },
  {
    question: "What is a Deep scan, and what are credits?",
    answer:
      "A Standard scan looks for public pages that show your image. A Deep scan searches further, using Google Lens for exact matches of your image, and uses one credit. New accounts get 5 credits once; Starter adds 15 every month, Plus 30, Pro 60 and Studio 150. You can also buy packs of 10, 25 or 60 credits, which cost more per scan than a plan. Pack credits never expire, while monthly plan credits do not carry over.",
  },
  {
    question: "How often are my artworks scanned automatically?",
    answer:
      "Free, Starter, Plus and Pro accounts can choose weekly or monthly. Studio can also choose daily. When a scheduled scan finds something new, we email you a count and a link to your matches.",
  },
  {
    question: "Is there a yearly option?",
    answer:
      "Yes. Starter is $49 a year, Plus $99, Pro $120 and Studio $240, instead of paying month by month. Use the Monthly / Yearly switch above the plans to compare.",
  },
  {
    question: "Why is the source hidden on Free?",
    answer:
      "On Free you still see that a possible copy exists and how strong the signal is, so you can judge whether it matters. Every paid plan also shows the page where it was found, with a link, and the guide and letters for reporting it.",
  },
  {
    question: "What about cancelling and refunds?",
    answer:
      "You can cancel a paid plan at any time and it stays active until the end of the period you paid for. Within 14 days of a purchase you can get a refund for credits you have not used. The full details are in the Refund Policy.",
  },
];

export default function PricingPage() {
  return (
    <LegalPage title="Pricing" wide active="pricing">
      <p className="max-w-2xl text-[15px] leading-relaxed text-[var(--text-muted)]">
        Start free and see whether {SITE_NAME} finds copies of your work. Paid
        plans show the exact page where each copy appears, and add room for
        more artworks and more scans.
      </p>

      <PlanCards />

      <section data-testid="credit-packs-section" className="space-y-3">
        <h2 className="font-heading text-[26px] font-semibold tracking-[-0.02em] text-[var(--text)]">
          Need more Deep scans?
        </h2>
        <p className="max-w-2xl text-[14px] leading-relaxed text-[var(--text-muted)]">
          Buy extra Deep scan credits whenever you like, with or without a
          plan. They are a one-time payment and never expire; monthly plan
          credits are used first. A plan costs less per scan than a pack.
        </p>
        <CreditPacks showSignedOutHint />
      </section>

      <p
        data-testid="pricing-note"
        className="rounded-card bg-[var(--surface-muted)] p-5 text-[13px] leading-relaxed text-[var(--text-muted)]"
      >
        {PRICING_NOTE}
      </p>

      <LegalSection heading="Questions about plans">
        <div className="glass divide-y divide-[var(--border)] rounded-card border border-[var(--border)]">
          {QUESTIONS.map((item) => (
            <div key={item.question} className="px-5 py-5">
              <h3 className="text-[16px] font-medium text-[var(--text)]">
                {item.question}
              </h3>
              <p className="mt-1 text-[14px] leading-relaxed text-[var(--text-muted)]">
                {item.answer}
              </p>
            </div>
          ))}
        </div>

        <p className="text-[14px]">
          More answers are on the{" "}
          <Link href="/help" className="text-[var(--primary)] underline">
            Help
          </Link>{" "}
          page
          {CONTACT_EMAIL ? (
            <>
              , or write to{" "}
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-[var(--primary)] underline"
              >
                {CONTACT_EMAIL}
              </a>
            </>
          ) : null}
          .
        </p>
      </LegalSection>
    </LegalPage>
  );
}
