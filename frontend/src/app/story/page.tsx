import type { Metadata } from "next";

import { AuthGate } from "@/components/AuthGate";
import { StoryPage } from "@/components/story/StoryPage";

/** Preview of the scroll-film landing page. Not indexed until it replaces "/". */
export const metadata: Metadata = {
  title: "TraceMyAssets preview",
  robots: { index: false, follow: false },
};

export default function StoryRoute() {
  return <AuthGate landing={<StoryPage />} />;
}
