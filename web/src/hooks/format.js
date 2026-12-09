export function money(cents, lang = "fr") {
  return new Intl.NumberFormat(lang === "en" ? "en-CA" : "fr-CA", {
    style: "currency",
    currency: "CAD",
  }).format((cents || 0) / 100);
}

export function dateTime(value, lang = "fr") {
  if (!value) return "—";
  return new Intl.DateTimeFormat(lang === "en" ? "en-CA" : "fr-CA", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "America/Toronto",
  }).format(new Date(value));
}

export const pname = (p, lang) => (lang === "en" ? p.name_en : p.name_fr);
