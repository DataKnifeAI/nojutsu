(() => {
  const THEME_KEY = "nojutsu-theme";
  const SEASON_KEY = "nojutsu-season";
  const MODES = ["system", "light", "dark"];
  const SEASON_CHOICES = [
    "auto",
    "spring",
    "summer",
    "autumn",
    "winter",
    "newyear",
    "valentine",
    "stpatrick",
    "easter",
    "july4",
    "halloween",
    "thanksgiving",
    "christmas",
    "default",
  ];
  const SEASON_LABELS = {
    auto: "Auto",
    spring: "Spring",
    summer: "Summer",
    autumn: "Autumn",
    winter: "Winter",
    newyear: "New Year",
    valentine: "Valentine",
    stpatrick: "St. Patrick",
    easter: "Easter",
    july4: "July 4",
    halloween: "Halloween",
    thanksgiving: "Thanksgiving",
    christmas: "Christmas",
    default: "Classic",
  };
  const THEME_COLORS = {
    spring: { light: "#d4537e", dark: "#f2a0b8" },
    summer: { light: "#1f7a8c", dark: "#f0c36a" },
    autumn: { light: "#c45c26", dark: "#e08a3c" },
    winter: { light: "#3d6f99", dark: "#9ec9ea" },
    newyear: { light: "#1d3b8b", dark: "#f0c36a" },
    valentine: { light: "#c43b5a", dark: "#f2a0b8" },
    stpatrick: { light: "#1f6b45", dark: "#8fdfb0" },
    easter: { light: "#7a5ea8", dark: "#d7c4f0" },
    july4: { light: "#b4232c", dark: "#f0c36a" },
    halloween: { light: "#d4651a", dark: "#f0a14a" },
    thanksgiving: { light: "#a15c2a", dark: "#e0b15a" },
    christmas: { light: "#b4232c", dark: "#1f6b45" },
    default: { light: "#e24b1a", dark: "#ff9a2e" },
  };

  function easterSunday(year) {
    const a = year % 19;
    const b = Math.floor(year / 100);
    const c = year % 100;
    const d = Math.floor(b / 4);
    const e = b % 4;
    const f = Math.floor((b + 8) / 25);
    const g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4);
    const k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const month = Math.floor((h + l - 7 * m + 114) / 31);
    const day = ((h + l - 7 * m + 114) % 31) + 1;
    return new Date(year, month - 1, day);
  }

  function thanksgivingDay(year) {
    const first = new Date(year, 10, 1);
    const offset = (4 - first.getDay() + 7) % 7;
    return new Date(year, 10, 1 + offset + 21);
  }

  function inRange(now, start, end) {
    return now >= start && now <= end;
  }

  function weekContaining(date) {
    const start = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    start.setDate(start.getDate() - start.getDay());
    const end = new Date(start);
    end.setDate(start.getDate() + 6);
    return [start, end];
  }

  function inHolidayWeek(stamp, date) {
    const [start, end] = weekContaining(date);
    return inRange(stamp, start, end);
  }

  function calendarSeason(now = new Date()) {
    const year = now.getFullYear();
    const month = now.getMonth();
    const day = now.getDate();
    const stamp = new Date(year, month, day);

    if (inHolidayWeek(stamp, new Date(year, 0, 1)) || inHolidayWeek(stamp, new Date(year + 1, 0, 1))) {
      return "newyear";
    }
    if (inHolidayWeek(stamp, new Date(year, 1, 14))) return "valentine";
    if (inHolidayWeek(stamp, easterSunday(year))) return "easter";
    if (inHolidayWeek(stamp, new Date(year, 2, 17))) return "stpatrick";
    if (inHolidayWeek(stamp, new Date(year, 6, 4))) return "july4";
    if (inHolidayWeek(stamp, new Date(year, 9, 31))) return "halloween";
    if (inHolidayWeek(stamp, thanksgivingDay(year))) return "thanksgiving";
    if (inHolidayWeek(stamp, new Date(year, 11, 25))) return "christmas";

    if (month === 11 || month === 0 || month === 1 || (month === 2 && day < 20)) return "winter";
    if ((month === 2 && day >= 20) || month === 3 || month === 4 || (month === 5 && day < 21)) return "spring";
    if ((month === 5 && day >= 21) || month === 6 || month === 7 || (month === 8 && day < 22)) return "summer";
    return "autumn";
  }

  function read(key, fallback) {
    try {
      return localStorage.getItem(key) || fallback;
    } catch (_) {
      return fallback;
    }
  }

  function write(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_) {
      /* ignore */
    }
  }

  function resolvedThemeColor(season, mode) {
    const light =
      mode === "light" ||
      (mode === "system" && window.matchMedia("(prefers-color-scheme: light)").matches);
    const palette = THEME_COLORS[season] || THEME_COLORS.default;
    return light ? palette.light : palette.dark;
  }

  function apply() {
    const storedMode = read(THEME_KEY, "system");
    const mode = MODES.includes(storedMode) ? storedMode : "system";
    const storedSeason = read(SEASON_KEY, "auto");
    const choice = SEASON_CHOICES.includes(storedSeason) ? storedSeason : "auto";
    const season = choice === "auto" ? calendarSeason() : choice;
    const root = document.documentElement;
    root.setAttribute("data-theme", mode);
    root.setAttribute("data-season", season);
    root.setAttribute("data-season-choice", choice);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", resolvedThemeColor(season, mode));
    return { mode, choice, season, label: SEASON_LABELS[season] || season };
  }

  function cycleMode() {
    const current = document.documentElement.getAttribute("data-theme") || "system";
    const next = MODES[(MODES.indexOf(current) + 1) % MODES.length];
    write(THEME_KEY, next);
    return apply();
  }

  function setSeason(choice) {
    const next = SEASON_CHOICES.includes(choice) ? choice : "auto";
    write(SEASON_KEY, next);
    return apply();
  }

  function cycleSeason() {
    const current = document.documentElement.getAttribute("data-season-choice") || "auto";
    const next = SEASON_CHOICES[(SEASON_CHOICES.indexOf(current) + 1) % SEASON_CHOICES.length];
    return setSeason(next);
  }

  window.NojutsuTheme = {
    SEASON_CHOICES,
    SEASON_LABELS,
    calendarSeason,
    apply,
    cycleMode,
    setSeason,
    cycleSeason,
  };

  apply();

  const scheme = window.matchMedia("(prefers-color-scheme: light)");
  const onScheme = () => apply();
  if (typeof scheme.addEventListener === "function") scheme.addEventListener("change", onScheme);
  else if (typeof scheme.addListener === "function") scheme.addListener(onScheme);
})();
