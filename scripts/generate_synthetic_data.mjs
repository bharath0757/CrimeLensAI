import fs from "node:fs/promises";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..");
const OUT = path.join(ROOT, "data", "synthetic");

function mulberry32(seed) {
  return () => {
    let value = (seed += 0x6d2b79f5);
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

const random = mulberry32(26189);
const pick = (items) => items[Math.floor(random() * items.length)];
const pad = (value, width) => String(value).padStart(width, "0");
const integer = (max) => Math.floor(random() * max);
const dateAt = (index) => new Date(Date.UTC(2026, 0, 1 + Math.floor(index / 4)));
const localTime = (date, hour, minute, dayOffset = 0) =>
  new Date(date.getTime() + ((dayOffset * 24 + hour) * 60 + minute - 330) * 60_000).toISOString();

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

const firstNames = [
  "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Deepak", "Divya", "Farhan",
  "Ishita", "Kabir", "Kavya", "Manoj", "Meera", "Neha", "Nikhil", "Pooja",
  "Pranav", "Priya", "Rahul", "Rajesh", "Rakesh", "Riya", "Rohan", "Sameer",
  "Sanjay", "Shreya", "Suresh", "Tanvi", "Varun", "Vikram",
];
const lastNames = [
  "Agarwal", "Bansal", "Chauhan", "Das", "Gupta", "Iyer", "Jain", "Kapoor",
  "Khan", "Kumar", "Mehta", "Mishra", "Nair", "Patel", "Rao", "Reddy",
  "Shah", "Sharma", "Singh", "Verma",
];
const locations = [
  "Bengaluru Central", "Chandni Chowk Delhi", "Charminar Hyderabad",
  "Gomti Nagar Lucknow", "Howrah Kolkata", "Indiranagar Bengaluru",
  "Kochi Marine Drive", "Mumbai Central", "Pune Camp", "Sector 17 Chandigarh",
  "T Nagar Chennai", "Vaishali Ghaziabad",
];
const towers = locations.map((location, index) => `TWR-${pad(index + 1, 3)}-${location.split(" ")[0].toUpperCase()}`);
const stateCodes = ["DL", "KA", "MH", "TN", "TS", "UP", "WB", "GJ", "RJ", "KL"];
const upiHandles = ["oksbi", "okaxis", "okicici", "ybl", "paytm", "upi"];

const persons = Array.from({ length: 240 }, (_, index) => ({
  id: `P-${pad(index + 1, 4)}`,
  name: `${firstNames[index % firstNames.length]} ${lastNames[Math.floor(index / firstNames.length) % lastNames.length]}`,
  phone: `+91${7000000000 + index * 7919}`.slice(0, 13),
  imei: `${860000000000000 + index * 1009}`,
  upi: `${firstNames[index % firstNames.length].toLowerCase()}.${pad(index + 1, 4)}@${upiHandles[index % upiHandles.length]}`,
  account: `${510000000000 + index * 3571}`,
  aadhaar: `${200000000000 + index * 7919}`,
  pan: `CLNAI${pad(index + 1, 4)}${String.fromCharCode(65 + (index % 26))}`,
}));

const incidentTypes = [
  (p, a, place, date) => `On ${date} at ${place}, the complainant reported a failed marketplace sale. ${p.name} listed a second-hand appliance and requested a deposit to ${p.upi}. The callback number was ${p.phone}. ${a.name} supplied a chat export for review.`,
  (p, a, place, date) => `A missing-person inquiry was entered on ${date} in ${place}. The family supplied ${p.name}'s contact number ${p.phone} and payment handle ${p.upi} from a receipt. ${a.name} was interviewed about the last known location.`,
  (p, a, place, date) => `A business in ${place} reported invoice diversion on ${date}. An edited invoice listed bank account number ${p.account} and UPI ${p.upi}. A callback to ${p.phone} was recorded. The name ${p.name} is unverified. ${a.name} supplied the original invoice.`,
  (p, a, place, date) => `On ${date} the reporting officer in ${place} took a statement from ${a.name} about unwanted calls. The contact number was ${p.phone}. A message attributed to ${p.name} also listed ${p.upi}. The account holder has yet to be verified.`,
  (p, a, place, date) => `On ${date} in ${place}, ${a.name} reported the theft of a phone. A recovered receipt listed ${p.upi} and number ${p.phone}. The receipt bears the name ${p.name}. Officers recorded the identifiers as leads pending verification.`,
];
const firs = Array.from({ length: 1_000 }, (_, index) => {
  const cluster = index % 40;
  const memberOffset = Math.floor(index / 40) % 5;
  const primary = persons[cluster * 5 + memberOffset];
  const associate = persons[cluster * 5 + (memberOffset + 1) % 5];
  const location = locations[cluster % locations.length];
  const vehicle = index % 6 === 0
    ? `${stateCodes[cluster % stateCodes.length]}${pad(cluster % 35 + 1, 2)}AB${pad(1000 + cluster * 7 + memberOffset, 4)}`
    : "";
  const date = dateAt(index).toISOString().slice(0, 10);
  const narrative = pick(incidentTypes)(primary, associate, location, date);
  return {
    case_id: `FIR-2026-${pad(index + 1, 4)}`,
    complaint: vehicle ? `${narrative} A witness noted vehicle ${vehicle} near the site.` : narrative,
    persons: `${primary.name}|${associate.name}`,
    phone: primary.phone,
    vehicle,
    upi_id: primary.upi,
    location,
    date,
  };
});

const member = (cluster, offset) => persons[cluster * 5 + offset];
const caseId = (index) => firs[index].case_id;
const cdr = [];
const transactions = [];
function call(caseIndex, caller, receiver, timestamp, duration, tower) {
  const cdr_id = `CDR-${pad(cdr.length + 1, 6)}`;
  cdr.push({ cdr_id, case_id: caseId(caseIndex), caller: caller.phone, receiver: receiver.phone,
    timestamp, duration, tower, imei: caller.imei });
  return cdr_id;
}
function transfer(caseIndex, sender, receiver, timestamp, amount) {
  const transaction_id = `TXN-${pad(transactions.length + 1, 7)}`;
  transactions.push({ sender: sender.account, receiver: receiver.account, amount: amount.toFixed(2),
    upi: receiver.upi, timestamp, transaction_id, case_id: caseId(caseIndex) });
  return transaction_id;
}

// Plant explicit events first. Background records are generated without using their labels.
const patternDate = new Date(Date.UTC(2026, 2, 6));
const patternCase = (cluster, event) => cluster + (5 + event % 4) * 40;
const launderingIds = Array.from({ length: 4 }, (_, i) =>
  transfer(patternCase(3, i), member(3, i), member(3, i + 1),
    localTime(patternDate, 11, i * 11), [508_000, 484_100, 450_000, 421_750][i]));
const muleIds = Array.from({ length: 9 }, (_, i) =>
  transfer(patternCase(11, i), member(11, i % 4), member(11, 4),
    localTime(patternDate, 16, i * 6), [9_800, 14_950, 26_000][i % 3] + i * 115));
const circularIds = Array.from({ length: 5 }, (_, i) =>
  transfer(patternCase(19, i), member(19, i), member(19, (i + 1) % 5),
    localTime(patternDate, 13, i * 9), 78_300 - i * 1_450));
const organizedCdrIds = Array.from({ length: 12 }, (_, i) =>
  call(patternCase(7, i), member(7, i % 3), member(7, (i + 1) % 3),
    localTime(patternDate, 20, 20 + i % 3 * 6, Math.floor(i / 3) * 2),
    40 + i * 11, "TWR-017-TRANSFER-STATION"));

while (cdr.length < 20_000) {
  const caseIndex = integer(firs.length);
  const cluster = caseIndex % 40;
  const offset = integer(5);
  const caller = member(cluster, offset);
  const receiver = random() < 0.86 ? member(cluster, (offset + 1 + integer(4)) % 5) : persons[integer(200)];
  if (caller === receiver) continue;
  const hour = random() < 0.94 ? 8 + integer(14) : integer(24);
  const timestamp = localTime(dateAt(caseIndex), hour, integer(60), -integer(8));
  const duration = random() < 0.12 ? 0 : 10 + Math.round(230 * -Math.log(1 - random()));
  const tower = random() < 0.82 ? towers[cluster % towers.length] : pick(towers);
  call(caseIndex, caller, receiver, timestamp, duration, tower);
}

while (transactions.length < 20_000) {
  const caseIndex = integer(firs.length);
  const cluster = caseIndex % 40;
  const amountProfile = random();
  // Individuals often pay the same merchants. A minority of records describe reimbursements,
  // family transfers, cross-district business payments or higher-ticket purchases.
  const sender = member(cluster, amountProfile < 0.9 ? integer(3) : 3 + integer(2));
  const receiver = random() < 0.025 ? persons[integer(200)] : member(cluster, amountProfile < 0.9 ? 3 + integer(2) : integer(3));
  if (sender === receiver) continue;
  const amount = amountProfile < 0.73 ? 45 + random() * random() * 3_500
    : amountProfile < 0.94 ? 2_500 + random() * 29_000
    : 31_000 + random() * random() * 315_000;
  const timestamp = localTime(dateAt(caseIndex), 7 + integer(16), integer(60), -integer(11));
  transfer(caseIndex, sender, receiver, timestamp, amount);
}

const caseIdsFor = (rows, field, ids) => {
  const selected = new Set(ids);
  return [...new Set(rows.filter((row) => selected.has(row[field])).map((row) => row.case_id))].sort();
};

const expectedPatterns = {
  dataset_version: "2.0.0",
  seed: 26189,
  disclaimer: "Entirely synthetic data for system validation; not linked to real people.",
  patterns: [
    {
      pattern_id: "PAT-LAUNDER-001",
      type: "money_laundering_chain",
      case_ids: caseIdsFor(transactions, "transaction_id", launderingIds),
      transaction_ids: launderingIds,
      explanation: "Four successive transfers forward a similar amount through a five-account chain.",
    },
    {
      pattern_id: "PAT-MULE-001",
      type: "mule_accounts",
      case_ids: caseIdsFor(transactions, "transaction_id", muleIds),
      transaction_ids: muleIds,
      account_ids: [member(11, 4).account],
      explanation: "Four senders converge on one account across four reports.",
    },
    {
      pattern_id: "PAT-CIRCULAR-001",
      type: "circular_transactions",
      case_ids: caseIdsFor(transactions, "transaction_id", circularIds),
      transaction_ids: circularIds,
      explanation: "Five successive transfers return funds to the originating account.",
    },
    {
      pattern_id: "PAT-PHONE-001",
      type: "organized_crime_phone_network",
      case_ids: caseIdsFor(cdr, "cdr_id", organizedCdrIds),
      cdr_ids: organizedCdrIds,
      phone_numbers: [0, 1, 2].map((i) => member(7, i).phone),
      explanation: "Three phones recur at the same tower in a short time window on four dates.",
    },
  ],
};

await Promise.all([
  fs.mkdir(path.join(OUT, "fir"), { recursive: true }),
  fs.mkdir(path.join(OUT, "cdr"), { recursive: true }),
  fs.mkdir(path.join(OUT, "transactions"), { recursive: true }),
  fs.mkdir(path.join(OUT, "expected-patterns"), { recursive: true }),
]);

await Promise.all([
  fs.writeFile(
    path.join(OUT, "fir", "fir_cases.csv"),
    toCsv(firs, ["case_id", "complaint", "persons", "phone", "vehicle", "upi_id", "location", "date"]),
  ),
  fs.writeFile(path.join(OUT, "fir", "fir_cases.json"), JSON.stringify(firs, null, 2) + "\n"),
  fs.writeFile(
    path.join(OUT, "cdr", "cdr.csv"),
    toCsv(cdr, ["cdr_id", "case_id", "caller", "receiver", "timestamp", "duration", "tower", "imei"]),
  ),
  fs.writeFile(
    path.join(OUT, "transactions", "transactions.csv"),
    toCsv(transactions, ["sender", "receiver", "amount", "upi", "timestamp", "transaction_id", "case_id"]),
  ),
  fs.writeFile(
    path.join(OUT, "expected-patterns", "fraud_patterns.json"),
    JSON.stringify(expectedPatterns, null, 2) + "\n",
  ),
]);

console.log(JSON.stringify({
  firs: firs.length,
  cdr_records: cdr.length,
  transactions: transactions.length,
  expected_patterns: expectedPatterns.patterns.length,
}));
