// Integration snippets generated from the user's links. Pure functions (no DOM), unit-tested.

import type { Locale } from './i18n/locale.svelte.js';
import type { Links } from './types.js';

export type SnippetLanguage = 'markdown' | 'html' | 'shell' | 'javascript';

export interface Snippet {
	id: 'markdown' | 'html' | 'iframe' | 'badge' | 'png' | 'curl' | 'websocket';
	language: SnippetLanguage;
	code: string;
}

export interface SnippetInput {
	links: Links;
	userId: string;
	/** Display name used in alt text. */
	name: string;
	pngEnabled?: boolean;
	locale?: Locale;
	altCard?: string;
	altBadge?: string;
	iframeTitle?: string;
}

/** Escape a value for a double-quoted HTML attribute. */
export function escapeHtmlAttr(value: string): string {
	return value
		.replace(/&/g, '&amp;')
		.replace(/"/g, '&quot;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;');
}

/** Make a URL safe inside Markdown `(...)`. */
export function markdownUrl(url: string): string {
	return url.replace(/ /g, '%20').replace(/\(/g, '%28').replace(/\)/g, '%29');
}

/** Escape text for Markdown image alt / link text. */
export function markdownText(text: string): string {
	return text.replace(/[\\[\]]/g, (c) => `\\${c}`);
}

/** Quote a value for a POSIX shell (single quotes). */
export function shellQuote(value: string): string {
	return `'${value.replace(/'/g, `'\\''`)}'`;
}

/** Origin (scheme + host) of the API, e.g. `https://statuscord.example`. */
export function apiOrigin(links: Links): string {
	try {
		return new URL(links.api).origin;
	} catch {
		return links.api.replace(/\/v1\/.*$/, '');
	}
}

/** Host name shown in the "switch from Lanyard" note. */
export function apiHost(links: Links): string {
	try {
		return new URL(links.api).host;
	} catch {
		return apiOrigin(links);
	}
}

export function websocketExample(socketUrl: string, userId: string): string {
	return `// Lanyard-compatible WebSocket: subscribe to live presence updates.
const socket = new WebSocket(${JSON.stringify(socketUrl)});
let heartbeat;

socket.addEventListener("message", (event) => {
  const { op, t, d } = JSON.parse(event.data);
  if (op === 1) {
    // Hello: start heartbeating, then subscribe.
    heartbeat = setInterval(() => socket.send(JSON.stringify({ op: 3 })), d.heartbeat_interval);
    socket.send(JSON.stringify({ op: 2, d: { subscribe_to_id: ${JSON.stringify(userId)} } }));
  } else if (op === 0 && (t === "INIT_STATE" || t === "PRESENCE_UPDATE")) {
    console.log(d.discord_status, d.activities, d.spotify);
  }
});

socket.addEventListener("close", () => clearInterval(heartbeat));
`;
}

export function kvExample(links: Links, userId: string, apiKey: string, key = 'location', value = 'Taipei'): string {
	const url = `${apiOrigin(links)}/v1/users/${encodeURIComponent(userId)}/kv/${encodeURIComponent(key)}`;
	return `curl -X PUT ${shellQuote(url)} \\
  -H ${shellQuote(`Authorization: ${apiKey}`)} \\
  --data ${shellQuote(value)}`;
}

export function buildSnippets(input: SnippetInput): Snippet[] {
	const { locale, userId } = input;
	const links = { ...input.links };
	// Keep English snippets and canonical profile/API URLs stable. Images and iframes
	// need an explicit locale because their host page may have no Statuscord cookies.
	if (locale && locale !== 'en') {
		for (const key of ['card_svg', 'badge_svg', 'card_png', 'embed'] as const) {
			const [path, query] = links[key].split('?', 2);
			const params = new URLSearchParams(query);
			params.set('lang', locale);
			links[key] = path + '?' + params;
		}
	}
	const altCard = input.altCard ?? 'Discord presence';
	const altBadge = input.altBadge ?? 'Discord status';
	const iframeTitle = input.iframeTitle ?? altCard;
	const alt = input.name ? `${altCard}: ${input.name}` : altCard;
	const attr = escapeHtmlAttr;

	const snippets: Snippet[] = [
		{
			id: 'markdown',
			language: 'markdown',
			code: `[![${markdownText(alt)}](${markdownUrl(links.card_svg)})](${markdownUrl(links.profile)})`
		},
		{
			id: 'html',
			language: 'html',
			code: `<a href="${attr(links.profile)}"><img src="${attr(links.card_svg)}" alt="${attr(alt)}" loading="lazy"></a>`
		},
		{
			id: 'iframe',
			language: 'html',
			code: `<iframe src="${attr(links.embed)}" title="${attr(iframeTitle)}" width="420" height="640" style="border:0;max-width:100%" loading="lazy"></iframe>`
		},
		{
			id: 'badge',
			language: 'markdown',
			code: `[![${markdownText(altBadge)}](${markdownUrl(links.badge_svg)})](${markdownUrl(links.profile)})`
		}
	];
	if (input.pngEnabled) {
		snippets.unshift({
			id: 'png',
			language: 'markdown',
			code: `[![${markdownText(alt)}](${markdownUrl(links.card_png)})](${markdownUrl(links.profile)})`
		});
	}
	snippets.push(
		{ id: 'curl', language: 'shell', code: `curl -s ${shellQuote(links.api)}` },
		{ id: 'websocket', language: 'javascript', code: websocketExample(links.socket, userId) }
	);
	return snippets;
}
