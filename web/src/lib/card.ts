// Card Studio helpers: CardConfig import/export, widget arrangement and token handling.

import type { CardConfig, ThemeSummary, ThemeToken, TokenChoice, WidgetInfo } from './types.js';

export const CARD_LIMITS = { theme: 64, layout: 32, widgets: 24, tokens: 64, tokenValue: 256 } as const;

export const DEFAULT_CARD: CardConfig = {
	theme: 'discord-dark',
	layout: 'profile',
	widgets: ['header', 'badges', 'custom_status', 'bio', 'activities', 'spotify'],
	transparent: false,
	tokens: {},
	adaptive_spotify: false
};

const CARD_KEYS = new Set(Object.keys(DEFAULT_CARD));

export type ImportResult =
	| { ok: true; card: CardConfig }
	| { ok: false; error: 'json' | 'shape' | 'unknownKey' | 'field'; key?: string };

function isRecord(v: unknown): v is Record<string, unknown> {
	return typeof v === 'object' && v !== null && !Array.isArray(v);
}

/**
 * Validate an imported card design. Accepts a bare CardConfig (what "Export" writes) or an
 * object with a `card` property. Missing fields take the defaults; unknown fields are rejected
 * because the server rejects them too.
 */
export function parseCardImport(text: string): ImportResult {
	let data: unknown;
	try {
		data = JSON.parse(text);
	} catch {
		return { ok: false, error: 'json' };
	}
	if (isRecord(data) && isRecord(data.card) && !('theme' in data)) data = data.card;
	if (!isRecord(data)) return { ok: false, error: 'shape' };
	for (const key of Object.keys(data)) {
		if (!CARD_KEYS.has(key)) return { ok: false, error: 'unknownKey', key };
	}
	if (!('theme' in data) && !('widgets' in data) && !('tokens' in data)) return { ok: false, error: 'shape' };

	const card: CardConfig = structuredClone(DEFAULT_CARD);
	const bad = (key: string): ImportResult => ({ ok: false, error: 'field', key });

	if ('theme' in data) {
		if (typeof data.theme !== 'string' || !data.theme || data.theme.length > CARD_LIMITS.theme) return bad('theme');
		card.theme = data.theme;
	}
	if ('layout' in data) {
		if (typeof data.layout !== 'string' || !data.layout || data.layout.length > CARD_LIMITS.layout) return bad('layout');
		card.layout = data.layout;
	}
	if ('widgets' in data) {
		const w = data.widgets;
		if (!Array.isArray(w) || w.length > CARD_LIMITS.widgets || !w.every((x) => typeof x === 'string' && x.length <= 64)) {
			return bad('widgets');
		}
		card.widgets = [...new Set(w as string[])];
	}
	for (const key of ['transparent', 'adaptive_spotify'] as const) {
		if (key in data) {
			if (typeof data[key] !== 'boolean') return bad(key);
			card[key] = data[key] as boolean;
		}
	}
	if ('tokens' in data) {
		const tk = data.tokens;
		if (!isRecord(tk)) return bad('tokens');
		const entries = Object.entries(tk);
		if (entries.length > CARD_LIMITS.tokens) return bad('tokens');
		for (const [k, v] of entries) {
			if (typeof v !== 'string' || k.length > 64 || v.length > CARD_LIMITS.tokenValue) return bad('tokens');
		}
		card.tokens = Object.fromEntries(entries) as Record<string, string>;
	}
	return { ok: true, card };
}

export function exportCardJson(card: CardConfig): string {
	const ordered: CardConfig = {
		theme: card.theme,
		layout: card.layout,
		widgets: [...card.widgets],
		transparent: card.transparent,
		tokens: { ...card.tokens },
		adaptive_spotify: card.adaptive_spotify
	};
	return JSON.stringify(ordered, null, 2) + '\n';
}

// ---------------------------------------------------------------------------- widgets

export interface WidgetItem {
	id: string;
	name: string;
	description: string;
	enabled: boolean;
	known: boolean;
}

/**
 * Items for the arrangement list: enabled widgets first in their saved order, then the
 * remaining available widgets. Saved ids the server doesn't list are kept (marked unknown).
 */
export function arrangeWidgets(available: WidgetInfo[], enabled: string[]): WidgetItem[] {
	const byId = new Map(available.map((w) => [w.id, w]));
	const items: WidgetItem[] = [];
	const seen = new Set<string>();
	for (const id of enabled) {
		if (seen.has(id)) continue;
		seen.add(id);
		const info = byId.get(id);
		items.push({
			id,
			name: info?.name ?? id,
			description: info?.description ?? '',
			enabled: true,
			known: Boolean(info) || available.length === 0
		});
	}
	for (const w of available) {
		if (seen.has(w.id)) continue;
		items.push({ id: w.id, name: w.name, description: w.description, enabled: false, known: true });
	}
	return items;
}

export function enabledWidgetIds(items: WidgetItem[]): string[] {
	return items.filter((i) => i.enabled).map((i) => i.id);
}

/** Return a copy of `list` with the element at `from` moved to index `to`. */
export function moveItem<T>(list: readonly T[], from: number, to: number): T[] {
	const copy = [...list];
	if (from < 0 || from >= copy.length) return copy;
	const target = Math.max(0, Math.min(copy.length - 1, to));
	const [item] = copy.splice(from, 1);
	copy.splice(target, 0, item);
	return copy;
}

// ---------------------------------------------------------------------------- tokens

/** Keep only overrides the theme defines. Returns the cleaned tokens and whether any were dropped. */
export function tokensForTheme(
	tokens: Record<string, string>,
	theme: ThemeSummary | undefined
): { tokens: Record<string, string>; dropped: boolean } {
	if (!theme) return { tokens: { ...tokens }, dropped: false };
	const kept = Object.fromEntries(Object.entries(tokens).filter(([k]) => k in theme.tokens));
	return { tokens: kept, dropped: Object.keys(kept).length !== Object.keys(tokens).length };
}

export function choiceOptions(token: ThemeToken): { value: string; label: string }[] {
	return (token.choices ?? []).map((c: TokenChoice) =>
		typeof c === 'string' ? { value: c, label: c } : { value: c.value, label: c.label ?? c.value }
	);
}

const LENGTH_RE = /^\d{1,4}(?:\.\d{1,2})?(?:px)?$/;
const COLOR_RE = /^(?:#(?:[\da-f]{3}|[\da-f]{6}|[\da-f]{8})|transparent)$/i;

/** Light client-side check of a token value; the server validates against the theme schema. */
export function tokenValueProblem(token: ThemeToken, value: string): 'color' | 'length' | null {
	const v = value.trim();
	if (token.type === 'color' && !COLOR_RE.test(v)) return 'color';
	if (token.type === 'length') {
		if (!LENGTH_RE.test(v)) return 'length';
		const n = Number.parseFloat(v);
		if ((token.min != null && n < token.min) || (token.max != null && n > token.max)) return 'length';
	}
	return null;
}
