import { describe, expect, it } from 'vitest';
// @ts-expect-error -- plain ESM build script without type declarations
import { externalizeInlineScripts } from './externalize-inline-scripts.mjs';

const SHELL = `<!doctype html><html><head>
<link href="/_app/immutable/entry/start.js" rel="modulepreload">
<script type="application/json" data-x>{"a":1}</script>
</head><body><div>
			<script>
				{
					const element = document.currentScript.parentElement;
					import("/_app/immutable/entry/start.js");
				}
			</script>
</div></body></html>`;

describe('externalizeInlineScripts', () => {
	it('moves inline classic scripts into hashed external files', () => {
		const { html, files } = externalizeInlineScripts(SHELL);
		expect(files).toHaveLength(1);
		expect(files[0].name).toMatch(/^bootstrap\.[0-9a-f]{16}\.js$/);
		expect(files[0].content).toContain('document.currentScript.parentElement');
		expect(html).toContain(`<script src="/_app/immutable/${files[0].name}"></script>`);
		expect(html).not.toContain('document.currentScript');
	});

	it('keeps JSON data blocks and external scripts untouched', () => {
		const { html } = externalizeInlineScripts(SHELL);
		expect(html).toContain('<script type="application/json" data-x>{"a":1}</script>');
		const ext = '<script src="/a.js"></script>';
		expect(externalizeInlineScripts(ext).html).toBe(ext);
	});

	it('preserves module type and is deterministic', () => {
		const input = '<script type="module">import "/x.js";</script>';
		const a = externalizeInlineScripts(input);
		const b = externalizeInlineScripts(input);
		expect(a.html).toMatch(/^<script type="module" src="\/_app\/immutable\/bootstrap\.[0-9a-f]+\.js"><\/script>$/);
		expect(a.files[0].name).toBe(b.files[0].name);
	});
});
