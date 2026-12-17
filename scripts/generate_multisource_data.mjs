import fs from "node:fs/promises";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..");
const OUT = path.join(ROOT, "data", "synthetic");
const FIR_JSON = path.join(OUT, "fir", "fir_cases.json");

function csvCell(value) {
  const text = String(value ?? "");
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

function toCsv(rows, columns) {
  return [
    columns.join(","),
    ...rows.map((row) => columns.map((column) => csvCell(row[column])).join(",")),
  ].join("\n") + "\n";
}

const firs = JSON.parse(await fs.readFile(FIR_JSON, "utf8"));
const pad = (value, width) => String(value).padStart(width, "0");

const criminalHistory = [
  {
    record_id: "CR-DEMO-001",
    case_id: "DEMO-FIR-001",
    person_name: "Suresh Sharma",
    offence_type: "Courier Phishing & Impersonation",
    ipc_section: "IPC 420",
    arrest_date: "2023-08-14",
    status: "CHARGESHEETED",
    district: "Lucknow",
    phone: "9000990189",
    vehicle: "UP 32 AB 2618",
    notes: "Prior cyber fraud arrest linked to Lucknow courier scam.",
  },
];

const surveillance = [
  {
    report_id: "SURV-DEMO-001",
    case_id: "DEMO-FIR-001",
    subject_name: "Suresh Sharma",
    location: "Charbagh Bus Stand, Lucknow",
    timestamp: "2026-01-15T18:30:00Z",
    observation: "Subject observed handing SIM envelopes near vehicle UP 32 AB 2618.",
    phone: "9000990189",
    vehicle: "UP 32 AB 2618",
    officer_unit: "STF-LKO-02",
  },
  {
    report_id: "SURV-DEMO-002",
    case_id: "DEMO-FIR-002",
    subject_name: "Priya Verma",
    location: "Kanpur Central Logistics Hub",
    timestamp: "2026-01-16T11:15:00Z",
    observation: "Vehicle UP 32 AB 2618 parked outside dispatch unit.",
    phone: "9000990189",
    vehicle: "UP 32 AB 2618",
    officer_unit: "STF-KNP-01",
  },
];

const socialMedia = [
  {
    post_id: "SM-DEMO-001",
    case_id: "DEMO-FIR-001",
    handle: "@suresh_courier_ops",
    platform: "Telegram",
    author_name: "Suresh Sharma",
    mentioned_handle: "@kanpur_dispatch_2618",
    timestamp: "2026-01-15T20:10:00Z",
    content: "Drop parcels and KYC link updates routed via Lucknow hub.",
    phone: "9000990189",
    location: "Lucknow",
    interaction_type: "MENTIONS",
  },
  {
    post_id: "SM-DEMO-002",
    case_id: "DEMO-FIR-001",
    handle: "@suresh_courier_ops",
    platform: "Telegram",
    author_name: "Suresh Sharma",
    mentioned_handle: "@mule_ops_hyd",
    timestamp: "2026-01-16T09:05:00Z",
    content: "Following mule payout channel.",
    phone: "9000990189",
    location: "Lucknow",
    interaction_type: "FOLLOWS",
  },
];

const intelligence = [
  {
    intel_id: "INT-DEMO-001",
    case_id: "DEMO-FIR-001",
    agency: "State Cyber Intelligence Cell",
    subject_name: "Suresh Sharma",
    risk_indicator: "CROSS_DISTRICT_HUB",
    timestamp: "2026-01-17T08:00:00Z",
    summary: "Intelligence note linking Suresh Sharma and North Star Trading mule accounts across Lucknow and Kanpur.",
    phone: "9000990189",
    vehicle: "UP 32 AB 2618",
    location: "Lucknow",
    organization: "North Star Trading",
  },
];

const offences = ["Financial Fraud", "Identity Spoofing", "Mule Account Laundering", "SIM Box Operation"];
const agencies = ["State Cyber Intelligence Cell", "Financial Intelligence Unit", "Special Task Force"];

for (let i = 0; i < 60; i += 1) {
  const fir = firs[i];
  const primary = fir.persons.split("|")[0];
  const ts = `2026-01-${pad((i % 25) + 1, 2)}T${pad((i * 3) % 24, 2)}:15:00Z`;
  criminalHistory.push({
    record_id: `CR-SYN-${pad(i + 1, 4)}`,
    case_id: fir.case_id,
    person_name: primary,
    offence_type: offences[i % offences.length],
    ipc_section: "IPC 420",
    arrest_date: `2024-${pad((i % 12) + 1, 2)}-${pad((i % 28) + 1, 2)}`,
    status: i % 2 === 0 ? "CHARGESHEETED" : "CONVICTED",
    district: fir.location,
    phone: fir.phone,
    vehicle: fir.vehicle,
    notes: `Prior record linked to ${primary} in ${fir.location}.`,
  });
  surveillance.push({
    report_id: `SURV-SYN-${pad(i + 1, 4)}`,
    case_id: fir.case_id,
    subject_name: primary,
    location: fir.location,
    timestamp: ts,
    observation: `Field team spotted ${primary} near ${fir.location} with vehicle ${fir.vehicle}.`,
    phone: fir.phone,
    vehicle: fir.vehicle,
    officer_unit: `SURV-UNIT-${pad((i % 8) + 1, 2)}`,
  });
  socialMedia.push({
    post_id: `SM-SYN-${pad(i + 1, 4)}`,
    case_id: fir.case_id,
    handle: `@${primary.toLowerCase().replace(/[^a-z0-9]/g, "_")}_${pad(i + 1, 2)}`,
    platform: i % 2 === 0 ? "Telegram" : "X",
    author_name: primary,
    mentioned_handle: `@broker_cluster_${pad((i % 12) + 1, 2)}`,
    timestamp: ts,
    content: `Coordinated drop near ${fir.location}.`,
    phone: fir.phone,
    location: fir.location,
    interaction_type: i % 3 === 0 ? "FOLLOWS" : "MENTIONS",
  });
  intelligence.push({
    intel_id: `INT-SYN-${pad(i + 1, 4)}`,
    case_id: fir.case_id,
    agency: agencies[i % agencies.length],
    subject_name: primary,
    risk_indicator: i % 4 === 0 ? "HIGH_SIM_CHURN" : "MULE_COORDINATOR",
    timestamp: ts,
    summary: `Corroborated alert connecting ${primary} (${fir.phone}) to cluster activity in ${fir.location}.`,
    phone: fir.phone,
    vehicle: fir.vehicle,
    location: fir.location,
    organization: agencies[i % agencies.length],
  });
}

await Promise.all([
  fs.mkdir(path.join(OUT, "criminal-history"), { recursive: true }),
  fs.mkdir(path.join(OUT, "surveillance"), { recursive: true }),
  fs.mkdir(path.join(OUT, "social-media"), { recursive: true }),
  fs.mkdir(path.join(OUT, "intelligence"), { recursive: true }),
]);

await Promise.all([
  fs.writeFile(
    path.join(OUT, "criminal-history", "criminal_history.csv"),
    toCsv(criminalHistory, ["record_id", "case_id", "person_name", "offence_type", "ipc_section", "arrest_date", "status", "district", "phone", "vehicle", "notes"]),
  ),
  fs.writeFile(
    path.join(OUT, "surveillance", "surveillance.csv"),
    toCsv(surveillance, ["report_id", "case_id", "subject_name", "location", "timestamp", "observation", "phone", "vehicle", "officer_unit"]),
  ),
  fs.writeFile(
    path.join(OUT, "social-media", "social_media.csv"),
    toCsv(socialMedia, ["post_id", "case_id", "handle", "platform", "author_name", "mentioned_handle", "timestamp", "content", "phone", "location", "interaction_type"]),
  ),
  fs.writeFile(
    path.join(OUT, "intelligence", "intelligence.csv"),
    toCsv(intelligence, ["intel_id", "case_id", "agency", "subject_name", "risk_indicator", "timestamp", "summary", "phone", "vehicle", "location", "organization"]),
  ),
]);

console.log(JSON.stringify({
  criminal_history: criminalHistory.length,
  surveillance: surveillance.length,
  social_media: socialMedia.length,
  intelligence: intelligence.length,
}));
