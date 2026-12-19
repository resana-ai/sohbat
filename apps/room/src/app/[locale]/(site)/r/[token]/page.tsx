import { setRequestLocale } from "next-intl/server";
import { Invitation } from "./invitation";

export default async function InvitationPage({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  return <Invitation token={token} />;
}
