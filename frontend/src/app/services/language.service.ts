import { Injectable, inject, signal } from "@angular/core";
import { TranslateService } from "@ngx-translate/core";

export type Language = "fr" | "en";

const LANG_KEY = "ncm_language";

@Injectable({ providedIn: "root" })
export class LanguageService {
  private translate = inject(TranslateService);

  readonly lang = signal<Language>(this.loadStored());

  constructor() {
    this.translate.setFallbackLang("en");
    this.applyLang(this.lang());
  }

  setLang(lang: Language): void {
    localStorage.setItem(LANG_KEY, lang);
    this.lang.set(lang);
    this.applyLang(lang);
  }

  private applyLang(lang: Language): void {
    document.documentElement.lang = lang;
    this.translate.use(lang);
  }

  private loadStored(): Language {
    return localStorage.getItem(LANG_KEY) === "en" ? "en" : "fr";
  }
}
