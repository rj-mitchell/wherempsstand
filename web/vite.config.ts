/// <reference types="vitest/config" />
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const here = (p: string) => fileURLToPath(new URL(p, import.meta.url));

/** The kit's stylesheets keep fixed names and are cached for an hour, so each page asks for them with the kit's own
 * hash (public/family/VERSION) in the address: after a kit update, a new page never gets an old stylesheet. */
const kitHash = readFileSync(here("./public/family/VERSION"), "utf8").match(/sha256 ([0-9a-f]{12})/)?.[1] ?? "";
const versionKit = (html: string) =>
  kitHash ? html.replace(/(href=")(\/family\/[\w-]+\.css)(")/g, `$1$2?v=${kitHash}$3`) : html;

/** Static pages share one header and footer: <!--#include header--> pulls in partials/header.html, and
 * <!--#include family/shelf--> the Where They Stand family kit's public/family/shelf.html (copied in by the kit's
 * sync.mjs; see docs/DESIGN.md, "The family kit"). The kit's footer.html leaves a place for the site's licence
 * sentence, which is partials/notices.html (src/family.ts does the same for the app).
 *
 * The two privacy notices take the blocks every Where They Stand site's notice shares from the kit as well (kit
 * 2.9.0; docs/DECISIONS.md, 73): <!--#include privacy/rights--> pulls in partials/privacy/rights.html, and
 * <!--#include privacy/measurement/rights--> the same block as it reads while measurement is on. That folder is
 * written by the kit's sync.mjs --privacy and is not under public/, so nothing in it has an address on the site:
 * the measurement version is a draft until the charity is registered. */
const NOTICES = "<!-- wts:notices -->";
const INCLUDE = /<!--#include (family\/|privacy\/(?:measurement\/)?)?([\w-]+)-->/g;

/** A page's source with its partials put in: the site's own, the kit's family elements and the kit's privacy
 * blocks. Partials may include other partials (the header includes the seal). */
export function withPartials(html: string): string {
  for (let depth = 0; depth < 5 && html.includes("<!--#include "); depth++) {
    html = html.replace(INCLUDE, (_m, folder: string | undefined, name: string) =>
      readFileSync(
        here(folder === "family/" ? `./public/family/${name}.html` : `./partials/${folder ?? ""}${name}.html`),
        "utf8",
      ),
    );
  }
  return html;
}

function partials(): Plugin {
  return {
    name: "html-partials",
    transformIndexHtml: {
      order: "pre",
      handler: (html) => {
        html = withPartials(html);
        html = html.replace(NOTICES, readFileSync(here("./partials/notices.html"), "utf8").trim());
        html = versionKit(html);
        // each page's link preview carries its own title and description
        const title = html.match(/<title>([^<]*)<\/title>/)?.[1];
        const description = html.match(/<meta name="description" content="([^"]*)"/)?.[1];
        if (title) html = html.replace(/(<meta property="og:title" content=")[^"]*(")/, `$1${title}$2`);
        if (description) html = html.replace(/(<meta property="og:description" content=")[^"]*(")/, `$1${description}$2`);
        return withoutNotes(html);
      },
    },
  };
}

/** The pages' comments are notes for whoever maintains the site ("decision 52", file names), so the built pages leave
 * them out. Two stay: the hello at the top of every page's head (partials/head.html), and the place the server puts
 * the home page's live element (<!--wts:live-->, hansard/api/live.py). */
export function withoutNotes(html: string): string {
  return html.replace(/[ \t]*<!--(?!wts:live-->|\s*Hello\.)[\s\S]*?-->(?:[ \t]*\n)?/g, "");
}

/** The home page, drawn before its scripts arrive. web/index.html carries the app's first drawing of the home page in
 * <template id="home-static">; after the build this writes dist/home.html, the page the server sends for "/", with
 * that drawing in the app's root, and takes the template out of dist/index.html, which the other pages are built on
 * (they bring their own text: hansard/api/plaintext.py). The header partial is the static pages' header, so the two
 * things the app does differently on the home page are made the same here: the site's name is the page's main
 * heading, and "Ask" is marked as the current page. */
export function homePage(html: string): { home: string; index: string } {
  const template = /(?:\s*<!--(?:(?!-->)[\s\S])*-->)?\s*<template id="home-static">([\s\S]*?)<\/template>/;
  const m = html.match(template);
  if (!m) throw new Error("index.html has no <template id=\"home-static\">");
  const index = html.replace(template, "\n    ");
  let drawn = m[1].trim();
  // the header is the static pages' own (the site's name a link, as on every family site; its headline is the page's
  // h1: docs/DECISIONS.md, 76), with "Ask" marked as the page the reader is on
  const swaps: [string, string][] = [['<a href="/">Ask</a>', '<a href="/" aria-current="page">Ask</a>']];
  for (const [from, to] of swaps) {
    if (!drawn.includes(from)) throw new Error(`the home page's header no longer has ${from}`);
    drawn = drawn.replace(from, to);
  }
  if (!index.includes('<div id="root"></div>')) throw new Error('index.html has no empty <div id="root">');
  return { home: index.replace('<div id="root"></div>', `<div id="root">${drawn}</div>`), index };
}

function homePageFile(): Plugin {
  return {
    name: "home-page",
    apply: "build",
    writeBundle(options) {
      const dir = options.dir ?? here("./dist");
      const { home, index } = homePage(readFileSync(`${dir}/index.html`, "utf8"));
      writeFileSync(`${dir}/home.html`, home);
      writeFileSync(`${dir}/index.html`, index);
    },
  };
}

export default defineConfig({
  plugins: [partials(), react(), homePageFile()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    rolldownOptions: {
      input: {
        main: here("./index.html"),
        methodology: here("./methodology.html"),
        status: here("./status.html"),
        corrections: here("./corrections.html"),
        named: here("./named.html"),
        resources: here("./resources.html"),
        glossary: here("./glossary.html"),
        about: here("./about.html"),
        privacy: here("./privacy.html"),
        // the privacy notice while measurement is on, served at /privacy then only (hansard/api/measure.py)
        privacyMeasurement: here("./privacy-measurement.html"),
        smallPrint: here("./small-print.html"),
        person: here("./person.html"),
        people: here("./people.html"),
        topics: here("./topics.html"),
        timeline: here("./timeline.html"),
        bills: here("./bills.html"),
        bill: here("./bill.html"),
        debate: here("./debate.html"),
        division: here("./division.html"),
        lords: here("./lords.html"),
        interests: here("./interests.html"),
        statutory: here("./statutory.html"),
        week: here("./week.html"),
        edms: here("./edms.html"),
        edm: here("./edm.html"),
        committees: here("./committees.html"),
        committee: here("./committee.html"),
        inquiry: here("./inquiry.html"),
        witnesses: here("./witnesses.html"),
        donations: here("./donations.html"),
        directorships: here("./directorships.html"),
        groups: here("./groups.html"),
        group: here("./group.html"),
        devolved: here("./devolved.html"),
        devolvedday: here("./devolvedday.html"),
        developers: here("./developers.html"),
        useIt: here("./use-it.html"),
        evidence: here("./evidence.html"),
        charts: here("./charts.html"),
        lighter: here("./lighter-side.html"),
        compare: here("./compare.html"),
        notfound: here("./404.html"),
        admin: here("./admin.html"),
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
  },
});
