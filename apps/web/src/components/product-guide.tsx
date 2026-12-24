import { ArrowLeft, Plus, ListChecks, MessagesSquare, ChartNoAxesCombined } from "lucide-react";
import { Link } from "@/i18n/navigation";

export function ProductGuide({ fa }: { fa: boolean }) {
  const steps = [
    {
      Icon: ListChecks,
      title: fa ? "یک نقش انتخاب کنید" : "Choose a role",
      description: fa
        ? "برای تمرین از الگوهای شغلی استفاده کنید یا متن آگهی‌تان را وارد کنید."
        : "Choose a role template for practice or paste a job description.",
    },
    {
      Icon: MessagesSquare,
      title: fa ? "به سؤال‌ها پاسخ دهید" : "Answer the questions",
      description: fa
        ? "هر پاسخ را با نمونه‌ای از تجربهٔ کاری خود دقیق‌تر کنید. می‌توانید به‌صورت متنی تمرین کنید."
        : "Practice in text and draw on your own experience to make each answer concrete.",
    },
    {
      Icon: ChartNoAxesCombined,
      title: fa ? "پیشرفتتان را مرور کنید" : "Review your progress",
      description: fa
        ? "بازخورد هر تمرین را با جلسه‌های قبلی مقایسه کنید و برای دور بعد آماده شوید."
        : "Compare feedback with previous sessions to prepare for the next round.",
    },
  ];
  return (
    <section className="product-guide" aria-labelledby="guide-title">
      <div>
        <h2 id="guide-title">{fa ? "از تمرین تا گفت‌وگوی واقعی" : "From rehearsal to interview"}</h2>
        <p>
          {fa
            ? "تمرین‌های شخصی از مصاحبه‌های سازمانی جدا می‌مانند. با حساب رسانا به هر دو دسترسی دارید."
            : "Use one Resana login for personal practice and employer interviews. Your practice history stays separate."}
        </p>
        <Link href="/practice">
          {fa ? "تمرین مصاحبه" : "Practice an interview"}
          <ArrowLeft aria-hidden className="size-5 ltr:rotate-180" />
        </Link>
      </div>
      <div>
        {steps.map(({ Icon, title, description }, index) => (
          <details key={title} open={index === 0}>
            <summary>
              <Icon aria-hidden />
              {title}
              <Plus aria-hidden />
            </summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
