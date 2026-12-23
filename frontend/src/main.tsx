import "@fontsource-variable/onest";
import "@fontsource/sofia-sans-condensed/600.css";
import "@fontsource/sofia-sans-condensed/700.css";
import "./index.css";
import { loadLang } from "./lib/i18n";
import "./lib/theme";

// Lug'at avval, ilova keyin: modul darajasidagi matnlar ham tanlangan tilda bo'ladi
void loadLang().then(() => import("./boot"));
