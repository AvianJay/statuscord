import { defineConfig } from 'vitest/config';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

// The Statuscord API (FastAPI) during development. `npm run dev` proxies every backend path
// to it, so the dashboard talks to the API same-origin exactly like in production.
// Override with STATUSCORD_DEV_BACKEND=http://host:port npm run dev
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};
const backend = env.STATUSCORD_DEV_BACKEND ?? 'http://127.0.0.1:8080';
const proxied = [
	'/api/', '/auth/', '/v1/', '/card/', '/embed/', '/badge/', '/static/',
	// Footer links that navigate away from the SPA, plus the schema used by /docs.
	'^/(?:legal|privacy|docs|openapi\\.json)?(?:\\?.*)?$'
];

export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// Single-page app: every dashboard URL is answered by `200.html`, which FastAPI
			// (src/statuscord/api/webapp.py) serves for /dashboard/** and /studio/**.
			adapter: adapter({ fallback: '200.html', strict: true })
			// CSP: no `csp` option here on purpose. `scripts/externalize-inline-scripts.mjs`
			// moves SvelteKit's inline bootstrap script into a hashed file after the build, so the
			// HTML contains no inline script at all and works under `script-src 'self'`.
			// FastAPI sends the Content-Security-Policy header (see docs/dashboard.md).
		})
	],
	server: {
		proxy: {
			...Object.fromEntries(proxied.map((prefix) => [prefix, { target: backend }])),
			'/socket': { target: backend.replace(/^http/, 'ws'), ws: true }
		}
	},
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'server',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}', 'scripts/**/*.{test,spec}.{js,ts}'],
					exclude: ['src/**/*.svelte.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
