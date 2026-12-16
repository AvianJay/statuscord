import { describe, expect, it } from 'vitest';
import { hexToInt, intToHex, isHexColor, toColorInputValue } from './color.js';
import {
	charCount,
	hasProfileErrors,
	isApplicationId,
	isValidLinkUrl,
	normalizeProfile,
	profileErrors,
	slugProblem
} from './validation.js';
import type { ProfileOverrides } from './types.js';

const base: ProfileOverrides = {
	display_name: null,
	bio: null,
	pronouns: null,
	accent_color: null,
	theme_primary_color: null,
	theme_accent_color: null,
	links: [],
	declared_badges: [],
	show_account_age_badge: false
};

describe('slugProblem', () => {
	it('accepts valid slugs (case-insensitive)', () => {
		expect(slugProblem('nelly')).toBeNull();
		expect(slugProblem('  N.e_l-ly2 ')).toBeNull();
		expect(slugProblem('ab')).toBeNull();
	});

	it('rejects malformed slugs', () => {
		for (const s of ['a', '-ab', 'ab-', 'a b', 'ä', 'x'.repeat(33)]) expect(slugProblem(s)).toBe('invalid');
	});

	it('rejects reserved and numeric slugs', () => {
		expect(slugProblem('dashboard')).toBe('reserved');
		expect(slugProblem('Studio')).toBe('reserved');
		expect(slugProblem('12345')).toBe('numeric');
	});
});

describe('links and ids', () => {
	it('only allows clean https URLs', () => {
		expect(isValidLinkUrl('https://example.com/x?y=1')).toBe(true);
		expect(isValidLinkUrl('http://example.com')).toBe(false);
		expect(isValidLinkUrl('javascript:alert(1)')).toBe(false);
		expect(isValidLinkUrl('https://exa mple.com')).toBe(false);
		expect(isValidLinkUrl('https://x.com/"onmouseover=')).toBe(false);
		expect(isValidLinkUrl('https://')).toBe(false);
	});

	it('recognises application ids', () => {
		expect(isApplicationId('367827983903490050')).toBe(true);
		expect(isApplicationId('abc')).toBe(false);
	});
});

describe('profile validation', () => {
	it('counts code points like the server', () => {
		expect(charCount('😀😀')).toBe(2);
		expect(charCount(null)).toBe(0);
	});

	it('flags over-long fields and bad links', () => {
		const errors = profileErrors({
			...base,
			display_name: 'x'.repeat(33),
			links: [
				{ label: 'ok', url: 'https://ok.example' },
				{ label: '', url: 'ftp://nope' }
			]
		});
		expect(errors.display_name).toBe(true);
		expect(errors.links).toEqual([
			{ label: false, url: false },
			{ label: true, url: true }
		]);
		expect(hasProfileErrors(errors)).toBe(true);
		expect(hasProfileErrors(profileErrors(base))).toBe(false);
	});

	it('normalises empty strings to null and trims links', () => {
		const out = normalizeProfile({
			...base,
			display_name: '  ',
			pronouns: ' she/her ',
			bio: 'hello\n\n',
			links: [{ label: ' Site ', url: ' https://a.example ' }]
		});
		expect(out.display_name).toBeNull();
		expect(out.pronouns).toBe('she/her');
		expect(out.bio).toBe('hello');
		expect(out.links).toEqual([{ label: 'Site', url: 'https://a.example' }]);
	});
});

describe('colours', () => {
	it('converts between integers and hex', () => {
		expect(intToHex(0xff8800)).toBe('#ff8800');
		expect(intToHex(0)).toBe('#000000');
		expect(intToHex(null, '#123456')).toBe('#123456');
		expect(intToHex(0x1000000, '#fff')).toBe('#fff');
		expect(hexToInt('#FF8800')).toBe(0xff8800);
		expect(hexToInt('f80')).toBe(0xff8800);
		expect(hexToInt('#12345')).toBeNull();
	});

	it('validates hex colours for colour inputs', () => {
		expect(isHexColor('#abc')).toBe(true);
		expect(isHexColor('rgb(0,0,0)')).toBe(false);
		expect(toColorInputValue('#ABC')).toBe('#aabbcc');
		expect(toColorInputValue('red')).toBeNull();
	});
});
