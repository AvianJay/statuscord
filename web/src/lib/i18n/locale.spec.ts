import { afterEach, describe, expect, it } from 'vitest';
import { badgeOption, widgetName } from './backend.js';
import { fmt, formatDate, language, selectLanguage, t } from './index.js';
import { catalogs, pickLocale, supported } from './locale.svelte.js';

function placeholders(value: unknown): unknown {
	if (typeof value === 'string') {
		expect(value.trim()).not.toBe('');
		return (value.match(/\{\w+\}/g) ?? []).sort();
	}
	if (Array.isArray(value)) return value.map(placeholders);
	if (value && typeof value === 'object') {
		return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, placeholders(v)]));
	}
	throw new Error('Catalogs must contain text');
}

describe('Statuscord UI languages', () => {
	afterEach(() => selectLanguage('en'));

	it('keeps all fields, tuples and placeholders in sync', () => {
		const reference = placeholders(catalogs.en);
		expect(placeholders(catalogs.ja)).toEqual(reference);
		expect(placeholders(catalogs['zh-TW'])).toEqual(reference);
	});

	it('matches supported tags in preference order with an English fallback', () => {
		expect(supported('zh-Hant-TW')).toBe('zh-TW');
		expect(supported('ZH_hk')).toBe('zh-TW');
		expect(supported(' JA-jp ')).toBe('ja');
		expect(supported('ja<script>')).toBeUndefined();
		expect(pickLocale(['fr', 'ja-JP', 'zh-TW'])).toBe('ja');
		expect(pickLocale(['__proto__', null, 'zh-', 'zhnotalocale'])).toBe('en');
	});

	it('switches messages, built-in labels and dates without translating profile values', () => {
		const iso = '2026-07-05T18:45:00Z';
		selectLanguage('zh-Hant');
		expect(t.nav.dashboard).toBe('控制台');
		expect(widgetName('header', 'Header')).toBe('頁首');
		selectLanguage('ja');
		selectLanguage('__proto__');
		expect(language.current).toBe('ja');
		expect(t.nav.dashboard).toBe('ダッシュボード');
		expect(widgetName('header', 'Header')).toBe('ヘッダー');
		expect(badgeOption('guild_booster_lvl2', 'Server Booster (2 months)')).toBe('サーバーブースト（2 か月）');
		expect(badgeOption('future-badge', 'Server Booster (2 months)')).toBe('Server Booster (2 months)');
		expect(widgetName('future-widget', 'Extension')).toBe('Extension');
		expect(fmt(t.nav.signedInAs, { name: '<Jay>{name}' })).toContain('<Jay>{name}');
		expect(formatDate(iso)).toBe(
			new Intl.DateTimeFormat('ja', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso))
		);
		selectLanguage('en');
		expect(widgetName('header', 'Header')).toBe('Header');
		expect(t.nav.dashboard).toBe('Dashboard');
	});
});
