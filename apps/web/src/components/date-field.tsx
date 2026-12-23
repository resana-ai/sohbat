"use client";

import { DatePicker } from "@resana/ui/date-picker";
import { useState } from "react";

/** A Jalali date input that submits an ISO date in a hidden field (works inside a plain form). */
export function DateField({
  name,
  id,
  min,
  defaultValue,
}: {
  name: string;
  id?: string;
  min?: string;
  defaultValue?: string;
}) {
  const [value, setValue] = useState<string | null>(defaultValue ?? null);
  return (
    <>
      <DatePicker id={id} value={value ?? undefined} onChange={setValue} min={min} clearable={false} />
      <input type="hidden" name={name} value={value ?? ""} />
    </>
  );
}
