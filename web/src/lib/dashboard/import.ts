import type { DiscordImport } from '#lib/types.js';
import { t } from '#lib/i18n/index.js';

const progress = ['tier', 'since', 'unlocked_at', 'next_unlocked_at', 'progress', 'target'];
const shapes: Record<string, string[]> = {
	badges: ['id', 'name', 'description', 'icon', 'category', 'rarity', ...progress],
	cosmetics: ['type', 'id', 'asset', 'sku_id'],
	connected_accounts: ['type', 'name', 'id'],
	links: ['label', 'url', 'emoji']
};

function object(value: unknown): value is Record<string, unknown> {
	return !!value && typeof value === 'object' && !Array.isArray(value);
}

function primitive(value: unknown): boolean {
	return value === null || typeof value === 'string' || (typeof value === 'number' && Number.isFinite(value));
}

function record(value: unknown, fields: string[]): boolean {
	return object(value) && Object.entries(value).every(([key, v]) => fields.includes(key) && primitive(v));
}

export type ImportField = keyof typeof t.importer.fields;

export function reviewImport(text: string, userId: string): DiscordImport {
	// Reject full API dumps, nested extras and credentials locally, before any request.
	if (new TextEncoder().encode(text).length > 96 * 1024) throw Error(t.importer.oversize);
	let data: unknown;
	try {
		data = JSON.parse(text);
	} catch {
		throw Error(t.importer.invalid);
	}
	if (!object(data) || data.version !== 1) throw Error(t.importer.invalid);
	if (data.user_id !== userId) throw Error(t.importer.account);
	const fields = available(data);
	if (!fields.length || fields.length !== Object.keys(data).length - 2) throw Error(t.importer.invalid);
	for (const field of fields) {
		const v = data[field];
		let ok = false;
		if (field === 'bio' || field === 'pronouns') ok = typeof v === 'string';
		else if (field === 'nitro' || field === 'boost') ok = record(v, progress);
		else if (field === 'theme_colors') ok = Array.isArray(v) && v.length === 2 && v.every(Number.isInteger);
		else if (Array.isArray(v)) ok = v.length > 0 && v.every((row) => record(row, shapes[field]));
		if (!ok) throw Error(t.importer.invalid);
	}
	if (/\b(?:bearer|basic)\s+\S+|(?:authorization|cookie|password|token|secret|session_id)\s*[:=]|mfa\.[\w-]{20,}|(?<![\w-])[\w-]{20,}\.[\w-]{5,}\.[\w-]{20,}/i.test(JSON.stringify(data)))
		throw Error(t.importer.invalid);
	return data as DiscordImport;
}

export function available(data: Record<string, unknown>): ImportField[] {
	return (Object.keys(t.importer.fields) as ImportField[]).filter((k) => Object.hasOwn(data, k));
}

export function selected(data: DiscordImport, keys: ImportField[]): DiscordImport {
	const picked: DiscordImport = { version: 1, user_id: data.user_id };
	for (const field of available(data)) if (keys.includes(field)) picked[field] = data[field];
	return picked;
}
