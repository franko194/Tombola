import type { ClientVisit, EventType } from "../types";

// Chilean public holidays. Update this list every year (source: official holiday calendar).
export const chileanHolidays: Record<string, string> = {
  "2026-01-01": "Año Nuevo",
  "2026-04-03": "Viernes Santo",
  "2026-04-04": "Sábado Santo",
  "2026-05-01": "Día del Trabajo",
  "2026-05-21": "Glorias Navales",
  "2026-06-07": "Toma del Morro de Arica",
  "2026-06-21": "Pueblos Indígenas",
  "2026-06-29": "San Pedro y San Pablo",
  "2026-07-16": "Virgen del Carmen",
  "2026-08-15": "Asunción de la Virgen",
  "2026-09-18": "Fiestas Patrias",
  "2026-09-19": "Glorias del Ejército",
  "2026-10-12": "Encuentro de Dos Mundos",
  "2026-10-31": "Iglesias Evangélicas",
  "2026-11-01": "Todos los Santos",
  "2026-12-08": "Inmaculada Concepción",
  "2026-12-25": "Navidad",
  "2027-01-01": "Año Nuevo",
  "2027-03-26": "Viernes Santo",
  "2027-03-27": "Sábado Santo",
  "2027-05-01": "Día del Trabajo",
  "2027-05-21": "Glorias Navales",
  "2027-06-07": "Toma del Morro de Arica",
  "2027-06-21": "Pueblos Indígenas",
  "2027-06-28": "San Pedro y San Pablo",
  "2027-07-16": "Virgen del Carmen",
  "2027-08-15": "Asunción de la Virgen",
  "2027-09-18": "Fiestas Patrias",
  "2027-09-19": "Glorias del Ejército",
  "2027-10-11": "Encuentro de Dos Mundos",
  "2027-10-31": "Iglesias Evangélicas",
  "2027-11-01": "Todos los Santos",
  "2027-12-08": "Inmaculada Concepción",
  "2027-12-25": "Navidad",
  "2028-01-01": "Año Nuevo",
  "2028-04-14": "Viernes Santo",
  "2028-04-15": "Sábado Santo",
  "2028-05-01": "Día del Trabajo",
  "2028-05-21": "Glorias Navales",
  "2028-06-07": "Toma del Morro de Arica",
  "2028-06-20": "Pueblos Indígenas",
  "2028-07-03": "San Pedro y San Pablo",
  "2028-07-16": "Virgen del Carmen",
  "2028-08-15": "Asunción de la Virgen",
  "2028-09-18": "Fiestas Patrias",
  "2028-09-19": "Glorias del Ejército",
  "2028-10-16": "Encuentro de Dos Mundos",
  "2028-10-27": "Iglesias Evangélicas",
  "2028-11-01": "Todos los Santos",
  "2028-12-08": "Inmaculada Concepción",
  "2028-12-25": "Navidad",
  "2029-01-01": "Año Nuevo",
  "2029-03-30": "Viernes Santo",
  "2029-03-31": "Sábado Santo",
  "2029-05-01": "Día del Trabajo",
  "2029-05-21": "Glorias Navales",
  "2029-06-07": "Toma del Morro de Arica",
  "2029-06-20": "Pueblos Indígenas",
  "2029-07-02": "San Pedro y San Pablo",
  "2029-07-16": "Virgen del Carmen",
  "2029-08-15": "Asunción de la Virgen",
  "2029-09-17": "Feriado adicional Fiestas Patrias",
  "2029-09-18": "Fiestas Patrias",
  "2029-09-19": "Glorias del Ejército",
  "2029-10-15": "Encuentro de Dos Mundos",
  "2029-11-01": "Todos los Santos",
  "2029-11-02": "Iglesias Evangélicas",
  "2029-12-08": "Inmaculada Concepción",
  "2029-12-25": "Navidad",
  "2030-01-01": "Año Nuevo",
  "2030-04-19": "Viernes Santo",
  "2030-04-20": "Sábado Santo",
  "2030-05-01": "Día del Trabajo",
  "2030-05-21": "Glorias Navales",
  "2030-06-07": "Toma del Morro de Arica",
  "2030-06-21": "Pueblos Indígenas",
  "2030-06-29": "San Pedro y San Pablo",
  "2030-07-16": "Virgen del Carmen",
  "2030-08-15": "Asunción de la Virgen",
  "2030-09-18": "Fiestas Patrias",
  "2030-09-19": "Glorias del Ejército",
  "2030-09-20": "Feriado adicional Fiestas Patrias",
  "2030-10-12": "Encuentro de Dos Mundos",
  "2030-10-31": "Iglesias Evangélicas",
  "2030-11-01": "Todos los Santos",
  "2030-12-08": "Inmaculada Concepción",
  "2030-12-25": "Navidad",
};

// Workday 9:00 to 18:00 with a lunch hour from 13:00 to 14:00, so 8 working hours.
const WORKDAY_START = 9 * 60;
const WORKDAY_END = 18 * 60;
const LUNCH_START = 13 * 60;
const LUNCH_END = 14 * 60;
export const WORKDAY_MINUTES = WORKDAY_END - WORKDAY_START - (LUNCH_END - LUNCH_START);

function toMinutes(time: string) {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
}

// Percentage of the workday taken by the confirmed events of a day. Overlapping events are not counted twice.
export function occupancyPercent(visits: Pick<ClientVisit, "start_time" | "end_time" | "tentative">[]) {
  const busy = new Set<number>();
  for (const visit of visits) {
    if (visit.tentative) continue;
    const start = Math.max(toMinutes(visit.start_time), WORKDAY_START);
    const end = Math.min(toMinutes(visit.end_time), WORKDAY_END);
    for (let minute = start; minute < end; minute++) {
      if (minute < LUNCH_START || minute >= LUNCH_END) busy.add(minute);
    }
  }
  return Math.round((busy.size / WORKDAY_MINUTES) * 100);
}

function formatTime(minutes: number) {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

// First free block of the workday around the confirmed events, used to prefill a new event on a busy day.
// Lunch counts as free so a block can cross it. Returns the whole workday when nothing is free.
export function suggestedSlot(visits: Pick<ClientVisit, "start_time" | "end_time" | "tentative">[]) {
  const busy = new Set<number>();
  for (const visit of visits) {
    if (visit.tentative) continue;
    for (let minute = toMinutes(visit.start_time); minute < toMinutes(visit.end_time); minute++) busy.add(minute);
  }
  const isLunch = (minute: number) => minute >= LUNCH_START && minute < LUNCH_END;
  let start = WORKDAY_START;
  while (start < WORKDAY_END && (busy.has(start) || isLunch(start))) start++;
  if (start >= WORKDAY_END) return { start: formatTime(WORKDAY_START), end: formatTime(WORKDAY_END) };
  let end = start;
  while (end < WORKDAY_END && !busy.has(end)) end++;
  return { start: formatTime(start), end: formatTime(end) };
}

export const eventTypes: { value: EventType; label: string; one: string; many: string }[] = [
  { value: "friday", label: "IA Friday", one: "IA Friday", many: "IA Fridays" },
  { value: "workshop", label: "Workshop", one: "workshop", many: "workshops" },
  { value: "hackathon", label: "Hackathon", one: "hackathon", many: "hackathons" },
  { value: "visit", label: "Visita de cliente", one: "visita de cliente", many: "visitas de clientes" },
  { value: "other", label: "Otro", one: "otro evento", many: "otros eventos" },
];

export const monthNames = [
  "Enero",
  "Febrero",
  "Marzo",
  "Abril",
  "Mayo",
  "Junio",
  "Julio",
  "Agosto",
  "Septiembre",
  "Octubre",
  "Noviembre",
  "Diciembre",
];

export type SummarySection = { title: string; lines: { bullet: boolean; text: string }[] };

// The AI answers in blocks separated by a blank line: a title on its own line followed by "- " bullets or plain text.
// It is parsed while the text is still being typed, so a half written block must not break anything.
export function parseSummary(text: string): SummarySection[] {
  return text
    .split(/\n\s*\n/)
    .map((block) => block.split("\n").map((line) => line.trim()).filter(Boolean))
    .filter((lines) => lines.length > 0)
    .map(([title, ...rest]) => ({
      title,
      lines: rest.map((line) => (line.startsWith("- ") ? { bullet: true, text: line.slice(2) } : { bullet: false, text: line })),
    }));
}

// Plain text for the speech engine: no bullet marks, and a pause after every title and every bullet.
export function speechText(text: string) {
  const sentence = (value: string) => (/[.!?:]$/.test(value) ? value : `${value}.`);
  return parseSummary(text)
    .map((section) => [sentence(section.title), ...section.lines.map((line) => sentence(line.text))].join(" "))
    .join(" ")
    .replace(/ %/g, " por ciento")
    .replace(/·/g, ",");
}
