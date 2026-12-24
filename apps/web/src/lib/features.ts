import { Mic, ChartNoAxesCombined, Users } from "lucide-react";

export function features(fa: boolean) {
  return [
    {
      href: "/practice",
      Icon: Mic,
      device: "microphone" as const,
      label: fa ? "تمرین مصاحبه" : "Interview practice",
      instructions: fa
        ? "نقش و نوع مصاحبه را انتخاب کنید و جزئیات الگو را ببینید. برای ذخیرهٔ تمرین وارد شوید. پیش از دادن اجازهٔ دسترسی به میکروفن، گزینه‌های پاسخ متنی را بررسی کنید."
        : "Filter by role and interview type, then open a template. Sign in to save a session. Review text response options before enabling the microphone.",
    },
    {
      href: "/practice/progress",
      Icon: ChartNoAxesCombined,
      device: "waveform" as const,
      label: fa ? "روند پیشرفت" : "Practice progress",
      instructions: fa
        ? "بعد از پایان تمرین، بازخورد را بخوانید و یک مهارت را برای تمرین بعدی انتخاب کنید. تاریخچهٔ تمرین‌هایتان را با جلسه‌های قبلی مقایسه کنید."
        : "Read the feedback after each session and choose one skill for the next round. Compare the results against your earlier practice history.",
    },
    {
      href: "/org/interviews",
      Icon: Users,
      device: "interview" as const,
      label: fa ? "مصاحبه‌های سازمان" : "Organisation interviews",
      instructions: fa
        ? "با دسترسی استخدام وارد سازمان شوید. یک الگوی منتشرشده را انتخاب و دعوت‌نامه صادر کنید. گزارش‌ها برای بازبینی تیم هستند و تصمیم نهایی را یک نفر ثبت می‌کند."
        : "Sign in with a recruiting role. Choose a published kit and send invitations. A person reviews the evidence and records the final decision.",
    },
  ] as const;
}
