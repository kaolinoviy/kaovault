"use client";

import { useTranslation } from "@/components/providers/LanguageProvider";
import { Lang } from "@/lib/i18n";

const LANGS: { code: Lang; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "ru", label: "RU" },
  { code: "kz", label: "KZ" },
];

export function LanguageSwitcher() {
  const { lang, setLang } = useTranslation();

  return (
    <div className="flex items-center gap-0 border border-[hsla(148,80%,52%,0.15)] bg-[hsla(148,80%,52%,0.03)] overflow-hidden">
      {LANGS.map(({ code, label }, i) => (
        <button
          key={code}
          onClick={() => setLang(code)}
          className={`
            font-terminal text-[9px] tracking-[0.18em] uppercase px-2.5 py-1.5
            transition-all duration-150 relative
            ${i < LANGS.length - 1 ? "border-r border-[hsla(148,80%,52%,0.12)]" : ""}
            ${lang === code
              ? "text-[hsl(var(--phosphor))] bg-[hsla(148,80%,52%,0.1)]"
              : "text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor-dim))] hover:bg-[hsla(148,80%,52%,0.05)]"
            }
          `}
          aria-label={`Switch language to ${label}`}
        >
          {lang === code && (
            <span
              className="absolute bottom-0 left-0 right-0 h-px"
              style={{
                background: "hsl(var(--phosphor))",
                boxShadow: "0 0 4px hsl(var(--phosphor))",
              }}
            />
          )}
          {label}
        </button>
      ))}
    </div>
  );
}
