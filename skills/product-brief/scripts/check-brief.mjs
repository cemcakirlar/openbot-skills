#!/usr/bin/env node
// Check a product brief for the parts a builder cannot start without.
// Usage: node check-brief.mjs <brief.md>
// Exit 0 prints BRIEF OK; exit 1 prints one problem per line, a usage line or
// a read error.

import { readFileSync } from "node:fs";

const REQUIRED = [
  "Goal",
  "In scope",
  "Out of scope",
  "Done when",
  "Pieces",
  "Assumptions",
  "Decision for the owner",
];

const VAGUE = [
  "fast",
  "quick",
  "clean",
  "modern",
  "nice",
  "better",
  "robust",
  "scalable",
  "intuitive",
  "user-friendly",
  "seamless",
  "powerful",
  "everyone",
];

const path = process.argv[2];
if (!path) {
  console.error("usage: node check-brief.mjs <brief.md>");
  process.exit(1);
}

let text;
try {
  text = readFileSync(path, "utf8");
} catch (error) {
  console.error(`cannot read ${path}: ${error.message}`);
  process.exit(1);
}

const problems = [];
const sections = new Map();
let current = null;
for (const line of text.split(/\r?\n/)) {
  const heading = line.match(/^##\s+(.+?)\s*$/);
  if (heading) {
    current = heading[1];
    sections.set(current, []);
  } else if (current) {
    sections.get(current).push(line);
  }
}

for (const name of REQUIRED) {
  if (!sections.has(name)) problems.push(`missing section: ## ${name}`);
}

const body = (name) => (sections.get(name) ?? []).join("\n").trim();
const bullets = (name) =>
  (sections.get(name) ?? []).filter((line) => /^\s*[-*]\s+\S/.test(line));
const numbered = (name) =>
  (sections.get(name) ?? []).filter((line) => /^\s*\d+[.)]\s+\S/.test(line));

if (sections.has("Goal")) {
  const goal = body("Goal").replace(/\s+/g, " ");
  if (goal.length < 20) problems.push("goal is too short to name who, what and why");
  if (/[,;]?\s(and|then)\s.+\b(build|add|create|make)\b/i.test(goal))
    problems.push("goal names a solution; keep it to who wants what, and why");
}

if (sections.has("In scope") && bullets("In scope").length < 3)
  problems.push("in scope needs at least 3 lines a user can do or see");

if (sections.has("Out of scope")) {
  const out = bullets("Out of scope");
  if (out.length === 0) problems.push("out of scope needs at least one line");
  for (const line of out) {
    if (!/\bbecause\b/i.test(line))
      problems.push(`out of scope line has no reason: ${line.trim().slice(0, 60)}`);
  }
}

if (sections.has("Done when")) {
  const done = numbered("Done when");
  if (done.length < 3) problems.push("done when needs at least 3 runnable checks");
  for (const line of done) {
    if (!/(→|->)/.test(line))
      problems.push(`done check needs an action and a result: ${line.trim().slice(0, 60)}`);
  }
}

const doneText = body("Done when").toLowerCase();
for (const word of VAGUE) {
  const hit = new RegExp(`\\b${word}\\b`).test(doneText);
  if (hit) problems.push(`done when uses a vague word: ${word}`);
}

if (sections.has("Pieces") && bullets("Pieces").length === 0 && !/\|/.test(body("Pieces")))
  problems.push("pieces needs a list or table with one lane per piece");

if (problems.length > 0) {
  for (const problem of problems) console.log(problem);
  process.exit(1);
}

console.log("BRIEF OK");
