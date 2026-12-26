#!/usr/bin/env node
// Cross-platform portable packager for AutoTodo Pro via AutoPacs.
//
// Usage:
//   bun scripts/package-portable.mjs --output-dir <dir> --commit <40-hex> --tag <vX.Y.Z>
//     [--os <linux|windows>] [--arch <aarch64|x86_64>]
//     [--launcher <path>] [--backend <path>] [--web-dist <dir>]
//     [--packager <pacs-packager>] [--pacs-root <path>]
//     [--patch-from-dir <oldBundleDir>] [--release-notes <text>]
//
// Outputs in <output-dir>:
//   - <id>-<ver>-<os>-<arch>-<sha12>.zip
//   - <id>-<ver>-<os>-<arch>-<sha12>.zip.sha256
//   - <id>-<ver>-<os>-<arch>-<sha12>.zip.filemap.json
//   - artifact.json
//   - <id>-<ver>-<os>-<arch>-<sha12>.zip.artifact.json (unique multi-platform upload copy for Plan A collect-release)

import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const defaultOs = process.platform === "win32" ? "windows" : "linux";
const defaultArch = process.arch === "arm64" ? "aarch64" : process.arch === "x64" ? "x86_64" : process.arch;

function copyTreeNoSymlinks(srcDir, dstDir) {
  if (!existsSync(srcDir)) throw new Error(`missing directory: ${srcDir}`);
  mkdirSync(dstDir, { recursive: true });
  for (const name of readdirSync(srcDir)) {
    const src = join(srcDir, name);
    const dst = join(dstDir, name);
    const stat = lstatSync(src);
    if (stat.isSymbolicLink()) {
      throw new Error(`symlink is not allowed in bundle input: ${src}`);
    }
    if (stat.isDirectory()) {
      copyTreeNoSymlinks(src, dst);
    } else if (stat.isFile()) {
      cpSync(src, dst);
    }
  }
}

function findBackendBinary(osName) {
  const ext = osName === "windows" ? ".exe" : "";
  const candidates = [
    join(repoRoot, "rust-workspace", "target", "release"),
    join(repoRoot, "rust-workspace", "target", "debug"),
  ];
  for (const dir of candidates) {
    if (!existsSync(dir)) continue;
    for (const name of readdirSync(dir)) {
      if (name.startsWith("auto-todo-") && name.endsWith(`-back${ext}`) && !name.endsWith(".d")) {
        const full = join(dir, name);
        if (lstatSync(full).isFile()) return full;
      }
    }
  }
  throw new Error(`cannot find compiled auto-todo-*-back${ext} under rust-workspace/target/{release,debug}`);
}

function findLauncherBinary(osName) {
  const ext = osName === "windows" ? ".exe" : "";
  const rel = join(repoRoot, "launcher", "target", "release", `auto-todo${ext}`);
  if (existsSync(rel)) return rel;
  const dbg = join(repoRoot, "launcher", "target", "debug", `auto-todo${ext}`);
  if (existsSync(dbg)) return dbg;
  throw new Error(`cannot find compiled launcher binary auto-todo${ext} under launcher/target/{release,debug}`);
}

async function main() {
  const { values } = parseArgs({
    options: {
      "output-dir": { type: "string" },
      commit: { type: "string" },
      tag: { type: "string" },
      version: { type: "string" },
      os: { type: "string" },
      arch: { type: "string" },
      launcher: { type: "string" },
      backend: { type: "string" },
      "web-dist": { type: "string" },
      packager: { type: "string" },
      "pacs-root": { type: "string" },
      products: { type: "string" },
      approvals: { type: "string" },
      "patch-from-dir": { type: "string" },
      "release-notes": { type: "string" },
    },
  });

  const outputDir = values["output-dir"];
  const commit = values.commit;
  const tag = values.tag;
  const osName = values.os || defaultOs;
  const arch = values.arch || defaultArch;
  const pacsRoot = resolve(values["pacs-root"] || join(repoRoot, "..", "auto-pacs"));

  if (!outputDir) throw new Error("--output-dir is required");
  if (!commit || !/^[0-9a-f]{40}$/u.test(commit)) throw new Error("--commit must be 40 lowercase hex chars");
  if (!tag) throw new Error("--tag is required");

  const { packagePayload, verifyPayload } = await import(pathToFileURL(join(pacsRoot, "scripts", "package-payload.mjs")).href);

  const ext = osName === "windows" ? ".exe" : "";
  const launcherBin = resolve(values.launcher || findLauncherBinary(osName));
  const backendBin = resolve(values.backend || findBackendBinary(osName));
  const webDistDir = resolve(values["web-dist"] || join(repoRoot, "gen", "front", "vue", "dist"));
  if (!existsSync(join(webDistDir, "index.html"))) {
    throw new Error(`missing built Vue production bundle: ${join(webDistDir, "index.html")} (run pnpm exec vite build first)`);
  }

  const stage = mkdtempSync(join(tmpdir(), "auto-todo-pkg-"));
  try {
    const inputDir = join(stage, "input");
    mkdirSync(inputDir, { recursive: true });

    const pacRaw = readFileSync(join(repoRoot, "pac.at"), "utf8");
    const verMatch = /version:\s*"([^"]+)"/u.exec(pacRaw);
    const effectiveVersion = values.version || verMatch?.[1] || "2.1.0";
    const effectivePac = join(stage, "pac.at");
    writeFileSync(
      effectivePac,
      pacRaw.replace(/version:\s*"[^"]+"/u, `version: "${effectiveVersion}"`),
      "utf8",
    );

    cpSync(launcherBin, join(inputDir, `auto-todo${ext}`));
    cpSync(backendBin, join(inputDir, `auto-todo-back${ext}`));
    copyTreeNoSymlinks(webDistDir, join(inputDir, "web"));
    cpSync(effectivePac, join(inputDir, "pac.at"));

    const products = resolve(values.products || join(pacsRoot, "catalog", "products.at"));
    const approvals = resolve(values.approvals || join(pacsRoot, "catalog", "approved-repositories.json"));
    const packager = values.packager || process.env.PACS_PACKAGER;

    const pkg = packagePayload({
      inputDir,
      pac: effectivePac,
      outputDir: resolve(outputDir),
      emitFilemap: true,
      patchFromDir: values["patch-from-dir"],
      os: osName,
      arch,
      commit,
      tag,
      entrypoint: `auto-todo${ext}`,
      releaseNotes: values["release-notes"],
      products,
      approvals,
      packager,
    });

    const verified = verifyPayload({
      pac: effectivePac,
      outputDir: resolve(outputDir),
      os: osName,
      arch,
      commit,
      tag,
      entrypoint: `auto-todo${ext}`,
      releaseNotes: values["release-notes"],
      products,
      approvals,
      packager,
    });
    if (!verified.verified) {
      throw new Error("packagePayload verify-only failed");
    }

    // Also emit unique per-platform `<zip>.artifact.json` for Plan A multi-platform GitHub Release upload
    const uniqueArtifactPath = join(resolve(outputDir), `${pkg.zip}.artifact.json`);
    cpSync(join(resolve(outputDir), "artifact.json"), uniqueArtifactPath);

    process.stdout.write(
      `${JSON.stringify(
        {
          verified: true,
          zip: pkg.zip,
          sha256: verified.sha256,
          bytes: verified.bytes,
          upload_assets: [
            pkg.zip,
            `${pkg.zip}.sha256`,
            `${pkg.zip}.filemap.json`,
            `${pkg.zip}.artifact.json`,
          ],
        },
        null,
        2,
      )}\n`,
    );
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }
}

main().catch((error) => {
  process.stderr.write(`package-portable failed: ${error.message}\n`);
  process.exitCode = 1;
});
