import Image from "next/image";
import Link from "next/link";
import { Epilogue } from "next/font/google";
import type { CSSProperties } from "react";

import { Wordmark } from "@/components/app/brand";
import { LandingAccountMenu } from "@/components/dashboard/AccountMenu";
import { Icon } from "@/components/dashboard/Icon";
import { AuthEntryButton } from "@/components/landing/AuthEntryButton";
import { FAQ, SOURCES, STEPS } from "@/components/landing/LandingPage";
import { MobileMenu } from "@/components/MobileMenu";
import { SiteFooter } from "@/components/SiteFooter";
import { NAV_LINKS } from "@/lib/nav";

import { ScrollFilm } from "./ScrollFilm";

const epilogue = Epilogue({
  subsets: ["latin"],
  weight: ["300", "400", "500"],
  variable: "--font-story",
});

/**
 * Dark ground taken from the film (#03080f, its darkest corner) with the
 * film's cyan kept for focus and small signals. The app's theme variables
 * are set here so shared parts (plan cards, footer) follow the page.
 */
const THEME = {
  "--background": "#03080f",
  "--surface": "#0a1420",
  "--surface-muted": "#0c1824",
  "--surface-raised": "#112030",
  "--surface-strong": "#16283a",
  "--glass": "rgb(10 20 32 / 0.72)",
  "--text": "#e6eef3",
  "--text-muted": "#a5b6c3",
  "--border": "rgb(230 238 243 / 0.1)",
  "--line-strong": "rgb(230 238 243 / 0.24)",
  "--primary": "#e6eef3",
  "--primary-strong": "#e6eef3",
  "--primary-soft": "#0f2333",
  "--on-primary": "#03080f",
  "--iris": "linear-gradient(120deg, #a6e9ff 0%, #6fd6f7 50%, #c4f0ff 100%)",
} as CSSProperties;

const H2 =
  "font-[family-name:var(--font-story)] text-[clamp(2.4rem,4.4vw,4.4rem)] font-normal leading-[1] tracking-[-0.04em] text-[#f1f6f9]";

const WRAP = "mx-auto w-full max-w-[1240px] px-6";

export function StoryPage() {
  return (
    <div
      className={`dark ${epilogue.variable} relative min-h-screen bg-[var(--background)] text-[var(--text)] [overflow-x:clip]`}
      style={THEME}
    >
      <style>{"html,body{background:#03080f}"}</style>

      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-[#e6eef3] focus:px-4 focus:py-2 focus:text-[#03080f]"
      >
        Skip to content
      </a>

      <header className="fixed inset-x-0 top-0 z-40">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-28 bg-gradient-to-b from-[#03080f]/80 to-transparent"
        />
        <div className={`${WRAP} relative flex h-[72px] items-center justify-between gap-4`}>
          <Wordmark />
          <nav
            aria-label="Main"
            className="hidden items-center gap-8 text-[14px] text-[var(--text-muted)] lg:flex"
          >
            {NAV_LINKS.map((link) => (
              <Link
                key={link.key}
                href={link.href}
                className="transition-colors hover:text-[var(--text)]"
              >
                {link.label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            {/* On phones "Sign in" lives in the menu so the bar stays short. */}
            <span className="hidden sm:block">
              <AuthEntryButton mode="login" variant="ghost" size="nav">
                Sign in
              </AuthEntryButton>
            </span>
            <AuthEntryButton mode="register" size="nav">
              Start free
            </AuthEntryButton>
            <LandingAccountMenu />
            <MobileMenu
              signIn={
                <AuthEntryButton mode="login" variant="ghost" size="menu">
                  Sign in
                </AuthEntryButton>
              }
            />
          </div>
        </div>
      </header>

      <main id="main">
        <ScrollFilm />

        {/* How it works: a real sequence, so the steps carry numbers. */}
        <section id="how-it-works" className="scroll-mt-20 py-28 sm:py-40">
          <div className={`${WRAP} grid gap-14 lg:grid-cols-[5fr_7fr] lg:gap-20`}>
            <div>
              <h2 className={H2}>Three steps, then we keep watch.</h2>
              <p className="mt-6 max-w-[34ch] text-[17px] leading-7 text-[var(--text-muted)]">
                You upload once. The scanning, the comparing and the emails
                about new finds happen without you.
              </p>
            </div>
            <ol className="divide-y divide-[var(--border)] border-y border-[var(--border)]">
              {STEPS.map((step) => (
                <li
                  key={step.number}
                  className="grid gap-3 py-8 sm:grid-cols-[5rem_1fr] sm:gap-8 sm:py-10"
                >
                  <span className="font-[family-name:var(--font-story)] text-[15px] tabular-nums text-[#63dcff]">
                    {step.number}
                  </span>
                  <div>
                    <h3 className="font-[family-name:var(--font-story)] text-[clamp(1.5rem,2.2vw,2rem)] font-normal leading-tight tracking-[-0.02em]">
                      {step.title}
                    </h3>
                    <p className="mt-3 max-w-[52ch] text-[16px] leading-7 text-[var(--text-muted)]">
                      {step.body}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Where we look */}
        <section id="sources" className="scroll-mt-20 py-28 sm:py-40">
          <div className={`${WRAP} grid items-center gap-14 lg:grid-cols-2 lg:gap-20`}>
            <div className="group relative aspect-[4/5] overflow-hidden rounded-[18px] lg:aspect-[5/6]">
              <Image
                src="/media/film/d/170.webp"
                alt="Glowing paths of light running through a dark field of floating picture frames"
                fill
                sizes="(min-width: 1024px) 600px, 100vw"
                className="object-cover object-[45%_50%] transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-[1.03]"
              />
            </div>
            <div>
              <h2 className={H2}>Two ways to search the public web.</h2>
              <p className="mt-6 max-w-[40ch] text-[17px] leading-7 text-[var(--text-muted)]">
                Every result, from either scan, is compared with your original
                the same way before it counts as a match.
              </p>
              <dl className="mt-12 grid gap-8">
                {SOURCES.map((source) => (
                  <div key={source.title} className="border-t border-[var(--border)] pt-6">
                    <dt className="flex items-center gap-3 text-[18px] font-medium">
                      <Icon name={source.icon} className="text-[20px] text-[#63dcff]" />
                      {source.title}
                    </dt>
                    <dd className="mt-2 max-w-[54ch] text-[15px] leading-6 text-[var(--text-muted)]">
                      {source.body}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </section>

        {/* What we cannot see: said plainly, set large. */}
        <section className="border-y border-[var(--border)] bg-[#050d17] py-28 sm:py-40">
          <div className={WRAP}>
            <p className="max-w-[18ch] font-[family-name:var(--font-story)] text-[clamp(2.4rem,5.4vw,5.6rem)] font-light leading-[1.02] tracking-[-0.045em] text-[#f1f6f9]">
              A match is a possible match, never proof of copying.
            </p>
            <div className="mt-14 grid gap-10 sm:grid-cols-2 lg:mt-20 lg:max-w-[920px]">
              <p className="text-[16px] leading-7 text-[var(--text-muted)]">
                We search only public pages that a search engine has indexed.
                Private groups, closed apps and some social networks are out of
                reach, and no match does not prove that no copy exists.
              </p>
              <p className="text-[16px] leading-7 text-[var(--text-muted)]">
                You review every result and decide what it is. We never contact
                anyone on your behalf, and any message goes from your own
                account.
              </p>
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="scroll-mt-20 py-28 sm:py-40">
          <div className={WRAP}>
            <h2 className={`${H2} max-w-[16ch]`}>Start free. Upgrade when you need more.</h2>
            <p className="mt-6 max-w-[52ch] text-[16px] leading-7 text-[var(--text-muted)]">
              Free for up to 3 artworks, no card needed. Paid plans add more
              artworks, more scans and the links to where a copy was found.
            </p>
            <p className="mt-10 text-[15px]">
              <Link
                href="/pricing"
                className="underline decoration-[var(--line-strong)] underline-offset-[6px] transition-colors hover:decoration-[var(--text)]"
              >
                See plans and prices
              </Link>
            </p>
          </div>
        </section>

        {/* Questions */}
        <section className="border-t border-[var(--border)] py-28 sm:py-40">
          <div className={`${WRAP} grid gap-14 lg:grid-cols-[5fr_7fr] lg:gap-20`}>
            <div>
              <h2 className={H2}>Questions artists ask first.</h2>
              <p className="mt-6 text-[15px] text-[var(--text-muted)]">
                More answers on the{" "}
                <Link
                  href="/help"
                  className="text-[var(--text)] underline decoration-[var(--line-strong)] underline-offset-[6px] transition-colors hover:decoration-[var(--text)]"
                >
                  Help page
                </Link>
                .
              </p>
            </div>
            <div className="divide-y divide-[var(--border)] border-y border-[var(--border)]">
              {FAQ.map((item) => (
                <details key={item.question} className="group py-6">
                  <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-6 text-[17px] leading-6">
                    {item.question}
                    <Icon
                      name="add"
                      className="shrink-0 text-[20px] text-[var(--text-muted)] transition-transform duration-300 group-open:rotate-45"
                    />
                  </summary>
                  <p className="mt-3 max-w-[62ch] text-[15px] leading-7 text-[var(--text-muted)]">
                    {item.answer}
                  </p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Close */}
        <section className="relative overflow-hidden py-32 sm:py-48">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-[#63dcff]/60 to-transparent"
          />
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 bottom-0 h-[45%] bg-[radial-gradient(60%_100%_at_50%_100%,rgb(99_220_255/0.12),transparent)]"
          />
          <div className={`${WRAP} relative text-center`}>
            <h2 className="mx-auto max-w-[14ch] font-[family-name:var(--font-story)] text-[clamp(2.6rem,6vw,6rem)] font-normal leading-[0.98] tracking-[-0.045em] text-[#f1f6f9]">
              Start with three artworks, free.
            </h2>
            <p className="mx-auto mt-6 max-w-[44ch] text-[17px] leading-7 text-[var(--text-muted)]">
              No credit card needed. We never publish your original or use
              your art to train models.
            </p>
            <div className="mt-10 flex justify-center">
              <AuthEntryButton mode="register" size="lg">
                Protect your first artwork
              </AuthEntryButton>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
