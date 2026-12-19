import { setRequestLocale } from "next-intl/server";
import { InterviewRoom } from "@/components/interview-room";

export default async function Page({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  return <InterviewRoom token={token} voice={false} />;
}
