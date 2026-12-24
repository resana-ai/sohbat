"use client";

import { IsoFigure, type IsoStep } from "@resana/ui/iso";
import { type Device, deviceScene } from "@resana/ui/iso/devices";
import { renderScene, VIEW } from "@resana/ui/iso/engine";
import {
  ArrowLeft,
  AudioLines,
  CalendarCheck,
  Library,
  MessagesSquare,
  Mic,
  Package,
  Route,
  Scale,
  Video,
} from "lucide-react";
import { useLocale } from "next-intl";
import { useMemo } from "react";
import { Link } from "@/i18n/navigation";

type Text = readonly [en: string, fa: string];
interface Place {
  icon: IsoStep["icon"];
  device: Device;
  label: Text;
  description: Text;
}

/** The pages a picture can lead to, each drawn as its own device. */
export const destinations = {
  "/org/interviews": {
    icon: MessagesSquare,
    device: "cardfile",
    label: ["Interviews", "مصاحبه‌ها"],
    description: ["Open Interviews", "رفتن به مصاحبه‌ها"],
  },
  "/org/kits": {
    icon: Package,
    device: "journal",
    label: ["Interview kits", "بسته‌های مصاحبه"],
    description: ["Open Interview kits", "رفتن به بسته‌های مصاحبه"],
  },
  "/org/live": {
    icon: Video,
    device: "interview",
    label: ["Live interviews", "مصاحبه‌های زنده"],
    description: ["Run an interview with your team.", "مصاحبه را همراه تیم برگزار کنید."],
  },
  "/org/question-bank": {
    icon: Library,
    device: "archive",
    label: ["Question bank", "بانک پرسش"],
    description: ["Open Question bank", "رفتن به بانک پرسش"],
  },
  "/org/compare": {
    icon: Scale,
    device: "compare",
    label: ["Compare interviews", "مقایسهٔ مصاحبه‌ها"],
    description: ["Open Compare interviews", "رفتن به مقایسهٔ مصاحبه‌ها"],
  },
  "/practice/plan": {
    icon: Route,
    device: "goal",
    label: ["Practice plan", "برنامهٔ تمرین"],
    description: ["Open Practice plan", "رفتن به برنامهٔ تمرین"],
  },
  "/practice/progress": {
    icon: AudioLines,
    device: "waveform",
    label: ["Progress", "روند پیشرفت"],
    description: ["Track your progress across practice sessions.", "روند تمرین‌هایتان را دنبال کنید."],
  },
  "/me/interviews": {
    icon: CalendarCheck,
    device: "booking",
    label: ["My interviews", "مصاحبه‌های من"],
    description: ["Open My interviews", "رفتن به مصاحبه‌های من"],
  },
  "/practice": {
    icon: Mic,
    device: "microphone",
    label: ["Practice", "تمرین"],
    description: ["Start a practice interview.", "یک مصاحبهٔ تمرینی را شروع کنید."],
  },
  "/practice#rehearsal": {
    icon: Mic,
    device: "camera",
    label: ["Practice", "تمرین"],
    description: ["Start a practice interview.", "یک مصاحبهٔ تمرینی را شروع کنید."],
  },
} as const satisfies Record<string, Place>;
export type Destination = keyof typeof destinations;

const HOME: readonly Destination[] = ["/practice", "/practice/progress", "/org/live"];
const PANEL: readonly Destination[] = ["/practice/progress", "/practice#rehearsal"];
const placed = (places: readonly Destination[]) =>
  deviceScene(places.map((id) => ({ id, device: destinations[id].device })));

/** The pages of this section as a scene. Its pieces answer to the pointer; its buttons lead to the pages they show. */
export function ProductFigure({
  panel = false,
  links = panel ? PANEL : HOME,
}: {
  panel?: boolean;
  links?: readonly Destination[];
}) {
  const fa = useLocale() === "fa";
  const pick = (text: Text) => text[fa ? 1 : 0];
  const key = links.join();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- the pages, not the array around them, make the scene
  const scene = useMemo(() => placed(links), [key]);
  return (
    <IsoFigure
      scene={scene}
      size={panel ? "panel" : "hero"}
      label={fa ? "تصویر تعاملی" : "Interactive picture"}
      steps={links.map((href) => ({
        id: href,
        href,
        icon: destinations[href].icon,
        label: pick(destinations[href].label),
        description: pick(destinations[href].description),
      }))}
      renderLink={(step) => (
        <Link className="product-step" href={step.href as Destination}>
          <step.icon aria-hidden className="size-4" />
          {step.label}
          <ArrowLeft aria-hidden className="size-4 ltr:rotate-180" />
        </Link>
      )}
    />
  );
}

const still = renderScene(placed(HOME));

/** The same scene as a still picture. */
export function ProductScene({ className = "" }: { className?: string }) {
  return (
    <svg
      aria-hidden
      className={`iso-scene ${className}`}
      viewBox={`0 0 ${VIEW[0]} ${VIEW[1]}`}
      dangerouslySetInnerHTML={{ __html: still }}
    />
  );
}
