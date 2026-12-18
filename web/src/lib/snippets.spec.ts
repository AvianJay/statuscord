import { describe, expect, it } from 'vitest';
import {
	apiHost,
	apiOrigin,
	buildSnippets,
	escapeHtmlAttr,
	kvExample,
	markdownUrl,
	shellQuote,
	websocketExample
} from './snippets.js';
import type { Links } from './types.js';

const ID = '80351110224678912';
const links: Links = {
	profile: 'https://sc.example/@nelly',
	profile_by_id: `https://sc.example/u/${ID}`,
	embed: `https://sc.example/embed/${ID}`,
	card_svg: `https://sc.example/card/${ID}.svg`,
	card_png: `https://sc.example/card/${ID}.png`,
	badge_svg: `https://sc.example/badge/${ID}.svg`,
	api: `https://api.sc.example/v1/users/${ID}`,
	api_snapshot: `https://api.sc.example/v1/users/${ID}/snapshot`,
	component_embed: `https://api.sc.example/v1/users/${ID}/component-embed`,
	socket: 'wss://api.sc.example/socket'
};

function byId(name = 'Nelly') {
	return Object.fromEntries(buildSnippets({ links, userId: ID, name }).map((s) => [s.id, s]));
}

describe('buildSnippets', () => {
	it('localizes rendered content without changing API, profile or input URLs', () => {
		const snippets = buildSnippets({ links, userId: ID, name: 'Phin', pngEnabled: true, locale: 'ja' });
		for (const snippet of snippets) {
			if (snippet.id === 'curl' || snippet.id === 'websocket') {
				expect(snippet.code).not.toContain('lang=');
			} else {
				expect(snippet.code).toContain('?lang=ja');
				expect(snippet.code).not.toContain(links.profile + '?');
			}
		}
		expect(links.embed).not.toContain('?');
	});

	it('builds a Markdown card image linking to the profile', () => {
		expect(byId().markdown.code).toBe(
			`[![Discord presence: Nelly](https://sc.example/card/${ID}.svg)](https://sc.example/@nelly)`
		);
	});

	it('offers GitHub README Markdown first with PNG enabled and keeps the SVG alternative', () => {
		const snippets = buildSnippets({
			links, userId: ID, name: 'Nicko', altCard: 'Discord 動態', locale: 'zh-TW', pngEnabled: true
		});
		expect(snippets[0]).toEqual({
			id: 'png',
			language: 'markdown',
			code: `[![Discord 動態: Nicko](${links.card_png}?lang=zh-TW)](${links.profile})`
		});
		expect(snippets.find((s) => s.id === 'markdown')?.code).toBe(
			`[![Discord 動態: Nicko](${links.card_svg}?lang=zh-TW)](${links.profile})`
		);
	});

	it('builds an HTML image wrapped in a profile link', () => {
		const code = byId().html.code;
		expect(code).toBe(
			`<a href="https://sc.example/@nelly"><img src="https://sc.example/card/${ID}.svg" alt="Discord presence: Nelly" loading="lazy"></a>`
		);
	});

	it('builds an iframe for the live embed', () => {
		const code = byId().iframe.code;
		expect(code).toContain(`src="https://sc.example/embed/${ID}"`);
		expect(code).toContain('title="Discord presence"');
		expect(code.startsWith('<iframe ')).toBe(true);
	});

	it('builds a compact badge', () => {
		expect(byId().badge.code).toBe(
			`[![Discord status](https://sc.example/badge/${ID}.svg)](https://sc.example/@nelly)`
		);
	});

	it('only offers a PNG snippet when PNG rendering is enabled', () => {
		expect(byId().png).toBeUndefined();
		const withPng = buildSnippets({ links, userId: ID, name: 'Nelly', pngEnabled: true });
		expect(withPng.find((s) => s.id === 'png')?.code).toContain(`/card/${ID}.png`);
	});

	it('builds a curl call for the Lanyard-compatible REST API', () => {
		expect(byId().curl.code).toBe(`curl -s 'https://api.sc.example/v1/users/${ID}'`);
	});

	it('builds a Lanyard-protocol WebSocket example against links.socket', () => {
		const code = byId().websocket.code;
		expect(code).toContain('new WebSocket("wss://api.sc.example/socket")');
		expect(code).toContain(`subscribe_to_id: "${ID}"`);
		expect(code).toContain('op: 3');
		expect(code).toContain('d.heartbeat_interval');
		expect(code).toContain('INIT_STATE');
		expect(code).toContain('PRESENCE_UPDATE');
	});

	it('escapes user-controlled names in HTML and Markdown', () => {
		const s = byId('<b>"x"</b> [y]');
		expect(s.html.code).toContain('alt="Discord presence: &lt;b&gt;&quot;x&quot;&lt;/b&gt; [y]"');
		expect(s.markdown.code).toContain('Discord presence: <b>"x"</b> \\[y\\]');
	});

	it('keeps snippet order stable', () => {
		expect(buildSnippets({ links, userId: ID, name: 'N' }).map((s) => s.id)).toEqual([
			'markdown',
			'html',
			'iframe',
			'badge',
			'curl',
			'websocket'
		]);
	});
});

describe('helpers', () => {
	it('escapes HTML attributes', () => {
		expect(escapeHtmlAttr(`a&b"c<d>`)).toBe('a&amp;b&quot;c&lt;d&gt;');
	});

	it('makes URLs safe for Markdown', () => {
		expect(markdownUrl('https://x/a (b)')).toBe('https://x/a%20%28b%29');
	});

	it('quotes shell arguments', () => {
		expect(shellQuote("it's")).toBe(`'it'\\''s'`);
	});

	it('derives the API origin and host', () => {
		expect(apiOrigin(links)).toBe('https://api.sc.example');
		expect(apiHost(links)).toBe('api.sc.example');
	});

	it('builds a KV example with the Authorization header', () => {
		const code = kvExample(links, ID, 'sc_KEY');
		expect(code).toContain(`curl -X PUT 'https://api.sc.example/v1/users/${ID}/kv/location'`);
		expect(code).toContain(`-H 'Authorization: sc_KEY'`);
		expect(code).toContain(`--data 'Taipei'`);
	});

	it('serialises ids safely in the WebSocket example', () => {
		expect(websocketExample('ws://h/socket', '1"2')).toContain('subscribe_to_id: "1\\"2"');
	});
});
