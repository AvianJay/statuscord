import { describe, expect, it } from 'vitest';
import {
	arrangeWidgets,
	DEFAULT_CARD,
	enabledWidgetIds,
	exportCardJson,
	moveItem,
	parseCardImport,
	tokensForTheme,
	tokenValueProblem,
	choiceOptions
} from './card.js';
import type { ThemeSummary } from './types.js';

describe('parseCardImport', () => {
	it('round-trips an exported card', () => {
		const card = { ...DEFAULT_CARD, theme: 'mono', tokens: { accent: '#ff0000' }, transparent: true };
		const result = parseCardImport(exportCardJson(card));
		expect(result).toEqual({ ok: true, card });
	});

	it('accepts a wrapper object with a card property', () => {
		const result = parseCardImport(JSON.stringify({ card: { theme: 'x' } }));
		expect(result.ok && result.card.theme).toBe('x');
	});

	it('fills missing fields with defaults', () => {
		const result = parseCardImport('{"theme":"glass"}');
		expect(result).toEqual({ ok: true, card: { ...DEFAULT_CARD, theme: 'glass' } });
	});

	it('rejects invalid JSON, non-objects and unrelated objects', () => {
		expect(parseCardImport('{nope')).toEqual({ ok: false, error: 'json' });
		expect(parseCardImport('[1,2]')).toEqual({ ok: false, error: 'shape' });
		expect(parseCardImport('{"transparent":true}')).toEqual({ ok: false, error: 'shape' });
	});

	it('rejects unknown keys like the server does', () => {
		expect(parseCardImport('{"theme":"a","css":"body{}"}')).toEqual({ ok: false, error: 'unknownKey', key: 'css' });
	});

	it('rejects wrong types and oversized values', () => {
		expect(parseCardImport('{"theme":5}')).toMatchObject({ ok: false, key: 'theme' });
		expect(parseCardImport(`{"theme":"${'a'.repeat(65)}"}`)).toMatchObject({ ok: false, key: 'theme' });
		expect(parseCardImport('{"theme":"a","widgets":"header"}')).toMatchObject({ ok: false, key: 'widgets' });
		expect(parseCardImport('{"theme":"a","transparent":"yes"}')).toMatchObject({ ok: false, key: 'transparent' });
		expect(parseCardImport('{"theme":"a","tokens":{"x":1}}')).toMatchObject({ ok: false, key: 'tokens' });
		const many = Object.fromEntries(Array.from({ length: 65 }, (_, i) => [`t${i}`, 'v']));
		expect(parseCardImport(JSON.stringify({ theme: 'a', tokens: many }))).toMatchObject({ ok: false, key: 'tokens' });
	});

	it('removes duplicate widgets', () => {
		const result = parseCardImport('{"theme":"a","widgets":["bio","bio","header"]}');
		expect(result.ok && result.card.widgets).toEqual(['bio', 'header']);
	});
});

describe('widgets', () => {
	const available = [
		{ id: 'header', name: 'Header', description: '' },
		{ id: 'bio', name: 'Bio', description: '' },
		{ id: 'spotify', name: 'Spotify', description: '' }
	];

	it('lists enabled widgets first, in saved order, then the rest', () => {
		const items = arrangeWidgets(available, ['spotify', 'header']);
		expect(items.map((i) => [i.id, i.enabled])).toEqual([
			['spotify', true],
			['header', true],
			['bio', false]
		]);
		expect(enabledWidgetIds(items)).toEqual(['spotify', 'header']);
	});

	it('keeps saved widgets the server does not list, marked unknown', () => {
		const items = arrangeWidgets(available, ['legacy']);
		expect(items[0]).toMatchObject({ id: 'legacy', enabled: true, known: false });
	});

	it('treats everything as known when the server lists no widgets', () => {
		expect(arrangeWidgets([], ['a'])[0].known).toBe(true);
	});

	it('moves items and clamps the target index', () => {
		expect(moveItem(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a']);
		expect(moveItem(['a', 'b', 'c'], 2, -5)).toEqual(['c', 'a', 'b']);
		expect(moveItem(['a', 'b'], 7, 0)).toEqual(['a', 'b']);
	});
});

describe('tokens', () => {
	const theme: ThemeSummary = {
		id: 't',
		name: 'T',
		description: '',
		preview: { background: '#000', foreground: '#fff', accent: '#f00' },
		supports_transparent: true,
		layouts: ['profile', 'compact'],
		tokens: {
			accent: { type: 'color', default: '#ff0000', label: 'Accent' },
			radius: { type: 'length', default: '12px', label: 'Radius' },
			density: { type: 'choice', default: 'cozy', label: 'Density', choices: ['cozy', { value: 'compact', label: 'Compact' }] }
		}
	};

	it('drops overrides the theme does not define', () => {
		expect(tokensForTheme({ accent: '#000000', gone: '1' }, theme)).toEqual({
			tokens: { accent: '#000000' },
			dropped: true
		});
		expect(tokensForTheme({ accent: '#000000' }, theme).dropped).toBe(false);
	});

	it('checks colour and length values', () => {
		expect(tokenValueProblem(theme.tokens.accent, '#abc')).toBeNull();
		expect(tokenValueProblem(theme.tokens.accent, 'red;}')).toBe('color');
		expect(tokenValueProblem(theme.tokens.accent, '#97979f1f')).toBeNull();
		expect(tokenValueProblem(theme.tokens.accent, 'rgb(1, 2, 3)')).toBe('color');
		expect(tokenValueProblem(theme.tokens.radius, '1.5rem')).toBe('length');
		expect(tokenValueProblem(theme.tokens.radius, '12')).toBeNull();
		expect(tokenValueProblem(theme.tokens.radius, '12.5px')).toBeNull();
	});

	it('uses the pixel limits from the theme schema', () => {
		const width = { ...theme.tokens.radius, min: 240, max: 640 };
		expect(tokenValueProblem(width, '239px')).toBe('length');
		expect(tokenValueProblem(width, '640')).toBeNull();
		expect(tokenValueProblem(width, '640.01px')).toBe('length');
	});

	it('normalises choices', () => {
		expect(choiceOptions(theme.tokens.density)).toEqual([
			{ value: 'cozy', label: 'cozy' },
			{ value: 'compact', label: 'Compact' }
		]);
	});
});
