#!/usr/bin/env node
// SPDX-License-Identifier: GPL-3.0-or-later
//
// Post-build step: move every inline executable <script> in the built HTML files into a
// content-hashed external file under `_app/immutable/`, so the dashboard runs under a strict
// Content-Security-Policy of `script-src 'self'` (no hashes or nonces needed).
//
// SvelteKit's SPA fallback page boots the app with a small classic inline script that uses
// `document.currentScript`. An external *classic* script (no `type="module"`, no async/defer)
// keeps the same semantics: it runs synchronously at the same position in the document.
//
// Usage: node scripts/externalize-inline-scripts.mjs [buildDir]

import { createHash } from 'node:crypto';
import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT_RE = /<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
const NON_EXECUTABLE_TYPES = new Set(['application/json', 'application/ld+json', 'text/template']);
const INLINE_HANDLER_RE = /<[a-z][^>]*\son[a-z]+\s*=\s*["']/i;

/** @param {string} attrs */
function attr(attrs, name) {
	const m = new RegExp(`\\s${name}\\s*=\\s*("([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i').exec(attrs);
	return m ? (m[2] ?? m[3] ?? m[4] ?? '') : null;
}

/**
 * Rewrite one HTML document.
 * @param {string} html
 * @param {{ publicDir?: string }} [options] URL directory for the extracted files.
 * @returns {{ html: string, files: { name: string, content: string }[] }}
 */
export function externalizeInlineScripts(html, options = {}) {
	const publicDir = (options.publicDir ?? '/_app/immutable').replace(/\/$/, '');
	/** @type {{ name: string, content: string }[]} */
	const files = [];
	const out = html.replace(SCRIPT_RE, (whole, attrs, body) => {
		if (attr(attrs, 'src') !== null) return whole;
		const type = (attr(attrs, 'type') ?? '').trim().toLowerCase();
		if (NON_EXECUTABLE_TYPES.has(type)) return whole;
		if (!body.trim()) return whole;
		if (type && type !== 'module' && type !== 'text/javascript' && type !== 'application/javascript') {
			throw new Error(`Unsupported inline <script type="${type}">`);
		}
		const content = body.replace(/^\s*\n/, '').replace(/\s+$/, '') + '\n';
		const hash = createHash('sha256').update(content).digest('hex').slice(0, 16);
		const name = `bootstrap.${hash}.js`;
		files.push({ name, content });
		const typeAttr = type === 'module' ? ' type="module"' : '';
		return `<script${typeAttr} src="${publicDir}/${name}"></script>`;
	});
	return { html: out, files };
}

/** @param {string} dir */
async function* htmlFiles(dir) {
	for (const entry of await readdir(dir, { withFileTypes: true })) {
		const full = path.join(dir, entry.name);
		if (entry.isDirectory()) {
			if (entry.name !== '_app') yield* htmlFiles(full);
		} else if (entry.name.endsWith('.html')) {
			yield full;
		}
	}
}

/** @param {string} buildDir */
export async function run(buildDir) {
	const target = path.join(buildDir, '_app', 'immutable');
	await mkdir(target, { recursive: true });
	let moved = 0;
	for await (const file of htmlFiles(buildDir)) {
		const source = await readFile(file, 'utf8');
		const { html, files } = externalizeInlineScripts(source);
		for (const f of files) await writeFile(path.join(target, f.name), f.content, 'utf8');
		// Safety net: nothing executable may remain inline.
		const leftover = externalizeInlineScripts(html).files.length;
		if (leftover || INLINE_HANDLER_RE.test(html)) {
			throw new Error(`${file}: inline script or event handler left after rewrite`);
		}
		if (files.length) await writeFile(file, html, 'utf8');
		moved += files.length;
		console.log(`csp: ${path.relative(buildDir, file)} -> ${files.length} script(s) externalized`);
	}
	return moved;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	const dir = path.resolve(process.argv[2] ?? 'build');
	run(dir).catch((err) => {
		console.error(err);
		process.exit(1);
	});
}
