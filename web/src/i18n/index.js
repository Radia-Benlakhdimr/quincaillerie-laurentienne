import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import fr from "./fr.json";
import en from "./en.json";

// ENF-10 : français par défaut (Charte de la langue française), anglais disponible.
const saved = typeof localStorage !== "undefined" ? localStorage.getItem("ql_lang") : null;

i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr }, en: { translation: en } },
  lng: saved || "fr",
  fallbackLng: "fr",
  interpolation: { escapeValue: false }, // React échappe déjà
});

i18n.on("languageChanged", (lng) => {
  try {
    localStorage.setItem("ql_lang", lng);
  } catch {
    /* navigation privée */
  }
  if (typeof document !== "undefined") document.documentElement.lang = lng;
});

export default i18n;
