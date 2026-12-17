import type { DiscordImport } from '#lib/types.js';
import { t } from '#lib/i18n/index.js';

export type ImportField = keyof typeof t.importer.fields;
type Row = Record<string, unknown>;
type Rule = (v: unknown) => boolean;

export const MAX_IMPORT = 96 * 1024;
function object(v: unknown): v is Row {
	return !!v && typeof v === 'object' && !Array.isArray(v);
}
const scalar: Rule = v => typeof v === 'string' || (typeof v === 'number' && Number.isFinite(v));
const text: Rule = v => typeof v === 'string';
const bool: Rule = v => typeof v === 'boolean';
const list = (check: Rule, limit: number): Rule => v => Array.isArray(v) && v.length <= limit && v.every(check);
const colors: Rule = v => Array.isArray(v) && v.length === 2 && v.every(Number.isInteger);
const cdn: Rule = v => typeof v === 'string' && !v.includes('..') &&
	/^https:\/\/cdn\.discordapp\.com\/(?:(?:embed\/)?avatars|banners|clan-badges|guild-tag-badges|avatar-decoration-presets|badge-icons|assets\/(?:collectibles|content|profile_effects)|media\/v1\/collectibles-shop)\/[a-zA-Z0-9_./-]+(?:\?(?:size=\d{1,4}|passthrough=true|passthrough=false)(?:&(?:size=\d{1,4}|passthrough=true|passthrough=false))*)?$/.test(v);
const reference: Rule = v => cdn(v) || (typeof v === 'string' && /^[\w./-]+$/.test(v) && !v.includes('..') && !v.startsWith('/'));

// Only inspect the explicit wire shape. Never forward a raw response or unknown nested keys.
function shape(fields: string, nested: Record<string, Rule> = {}): Rule {
	const keys = new Set(fields.split(' ').filter(Boolean));
	return v => object(v) && Object.entries(v).every(([key, value]) => {
		if (Object.hasOwn(nested, key)) return value === null || nested[key](value);
		return keys.has(key) && (value === null || scalar(value));
	});
}
const progress = 'tier since unlocked_at next_unlocked_at progress target';
const history = progress + ' unit milestone_text';
const badge = 'id name description icon category rarity ';
const claim = shape(badge + history + ' directory_id link next_tier leveling_instructions', {
	displayed: bool, earned: bool, icon_url: cdn, simple_icon: reference, artwork: reference,
	milestones: list(shape(history), 64)
});
const cosmetic = shape('type id asset sku_id product_id item_id store_listing_id name description label palette expires_at animation_type inner_width overflow_bottom overflow_top overflow_horizontal', {
	static_frame_src: cdn, reduced_motion_src: cdn, thumbnail_preview_src: cdn,
	still: shape('', { src: reference }),
	layers: list(shape('id type anchor order', { src: reference, responsive: bool }), 16),
	effects: list(shape('width height duration start loop_delay z_index', {
		src: reference, loop: bool, position: shape('x y')
	}), 32)
});
const links = list(shape('label url emoji'), 8);
const v1 = shape('version user_id', {
	bio: text, pronouns: text, theme_colors: colors, nitro: shape(progress), boost: shape(progress),
	badges: list(shape(badge + progress), 256), cosmetics: list(shape('type id asset sku_id'), 32),
	connected_accounts: list(shape('type name id'), 32), links
});
const v2 = shape('version user_id generated_at', {
	source: shape('build_id'),
	profile: shape('id username global_name avatar banner accent_color', {
		avatar_url: cdn, banner_url: cdn, bio: text, pronouns: text, theme_colors: colors
	}),
	appearance: shape('', { display_name_styles: shape('font_id effect_id', { colors: list(Number.isInteger, 16) }) }),
	clan_badge: shape('guild_id tag badge', { badge_url: cdn }),
	avatar_decoration: cosmetic, nameplate: cosmetic, profile_effect: cosmetic, profile_frame: cosmetic,
	collectibles: list(cosmetic, 32), badges: list(claim, 256), nitro: shape(history), boost: shape(history),
	badge_directory: shape('', { displayed_ids: list(text, 256), earned_ids: list(text, 256), catalog: list(claim, 512) }),
	assets: list(shape('type id sku_id variant width height mime_type size sha256', { url: cdn }), 512),
	connections: list(shape('type name id url'), 32), links
});

export function reviewImport(raw: string, userId: string): DiscordImport {
	if (new TextEncoder().encode(raw).length > MAX_IMPORT) throw Error(t.importer.oversize);
	let data: unknown;
	try { data = JSON.parse(raw); } catch { throw Error(t.importer.invalid); }
	if (!object(data) || !(data.version === 1 ? v1(data) : data.version === 2 && v2(data)))
		throw Error(t.importer.invalid);
	const id = object(data.profile) ? data.profile.id : null;
	if ((data.user_id ?? id) !== userId || (id != null && id !== userId)) throw Error(t.importer.account);
	if (!available(data).length || /\b(?:bearer|basic)\s+\S+|(?:authorization|cookie|password|token|secret|session_id)\s*[:=]|mfa\.[\w-]{20,}|(?<![\w-])[\w-]{20,}\.[\w-]{5,}\.[\w-]{20,}/i.test(JSON.stringify(data)))
		throw Error(t.importer.invalid);
	return { ...data, user_id: userId } as DiscordImport;
}

// Group an image with its CDN reference, not with the rest of the profile.
const profileGroups: Partial<Record<ImportField, string[]>> = {
	identity: ['username', 'global_name'], avatar: ['avatar', 'avatar_url'], banner: ['banner', 'banner_url'],
	bio: ['bio'], pronouns: ['pronouns'], theme_colors: ['theme_colors'], accent_color: ['accent_color']
};
export function reviewValue(data: Row, field: ImportField): unknown {
	const keys = data.version === 2 && profileGroups[field];
	if (!keys) return data[field];
	const profile = object(data.profile) ? data.profile : {};
	return Object.fromEntries(keys.filter(k => profile[k] != null).map(k => [k, profile[k]]));
}
export function available(data: Row): ImportField[] {
	return (Object.keys(t.importer.fields) as ImportField[]).filter(field => {
		const value = reviewValue(data, field);
		return value != null && (typeof value !== 'object' || Object.keys(value).length > 0);
	});
}

export function hasArtwork(value: unknown) {
	return object(value) && ((typeof value.sku_id === 'string' && /^[1-9]\d{14,19}$/.test(value.sku_id))
		|| object(value.still) || !!value.static_frame_src || !!value.reduced_motion_src
		|| [value.layers, value.effects].some(v => Array.isArray(v) && v.length));
}

export function badgeChoices(data: DiscordImport) {
	const directory = data.badge_directory;
	const order = object(directory) && Array.isArray(directory.displayed_ids) ? directory.displayed_ids : null;
	const badges = new Map<string, { id: string; name: string; description: string }>();
	for (const row of Array.isArray(data.badges) ? data.badges : []) {
		if (!object(row) || typeof row.id !== 'string' || row.displayed === false || row.earned === false) continue;
		badges.set(row.id, { id: row.id, name: String(row.name ?? row.id), description: String(row.description ?? '') });
	}
	return Array.from(new Set(order ?? badges.keys())).flatMap(id => badges.get(id) ?? []);
}

export function selected(data: DiscordImport, keys: ImportField[], excluded: string[] = [], badgeOrder?: string[]): DiscordImport {
	const picked: DiscordImport = { version: data.version, user_id: data.user_id };
	const profile: Row = {};
	for (const key of available(data)) {
		if (!keys.includes(key)) continue;
		const value = reviewValue(data, key);
		if (data.version === 2 && profileGroups[key]) Object.assign(profile, value);
		else if (Array.isArray(value)) {
			const rows = value.filter((_, i) => !excluded.includes(`${key}:${i}`));
			if (rows.length) picked[key] = rows;
		} else picked[key] = value;
	}
	if (data.version === 2 && keys.includes('badges') && Array.isArray(picked.badges)) {
		const rows = new Map(picked.badges.map(row => [row.id, row]));
		const choices = badgeChoices(data).map(b => b.id);
		const order = (badgeOrder ?? choices).filter(id => rows.has(id) && choices.includes(id));
		picked.badges = order.map(id => rows.get(id));
		// Import display order with the badges, not the separate private catalog or earned list.
		if (order.length !== choices.length || (object(data.badge_directory) && Array.isArray(data.badge_directory.displayed_ids))) {
			picked.badge_directory = { ...(object(picked.badge_directory) ? picked.badge_directory : {}), displayed_ids: order };
		}
	}
	if (Object.keys(profile).length) picked.profile = { id: data.user_id, ...profile };
	return picked;
}
