import { describe, expect, it, vi } from 'vitest';
// @ts-expect-error -- browser tsconfig intentionally omits Node types; this fixture runs only in Vitest
import { runInNewContext } from 'node:vm';
import { badgeChoices, reviewImport, selected } from './import.js';
import source from './self-export.js.txt?raw';

const user = '94490510688792576';
const sku = '123456789012345678';
const cdn = 'https://cdn.discordapp.com';
const hash = 'a'.repeat(32);
const script = source.replace('__STATUSCORD_USER_ID__', user);
const self = { getCurrentUser: () => ({ id: user, get token() { throw Error('not for export'); } }) };
function run(client: object, globals = {}, code = script) {
	return runInNewContext(code, {
		location: { origin: 'https://discord.com' }, console: { log: vi.fn(), info: vi.fn() },
		Vencord: { Webpack: { Common: client } }, copy: vi.fn(), TextEncoder, URL, ...globals
	});
}

describe('Discord Web self export', () => {
	it('uses loaded stock client exports without installing a plugin or loading modules', async () => {
		const get = vi.fn().mockResolvedValue({ body: { user: { id: user, username: 'me' } } });
		class UserStore { static displayName = 'UserStore'; getCurrentUser = self.getCurrentUser; }
		class UserProfileStore { static displayName = 'UserProfileStore'; getUserProfile = () => ({ userId: user, bio: 'mine' }); }
		const noop = vi.fn();
		const runtime = {
			m: {
				1: runInNewContext('() => class {static displayName="UserStore"}'),
				2: runInNewContext('() => class {static displayName="UserProfileStore"}'),
				3: runInNewContext('() => (_errors.bind(null,"get"),retry_after)'),
				4: function () { return 'unrelated'; }
			},
			c: {
				1: { exports: { default: new UserStore() } }, 2: { exports: { A: new UserProfileStore() } },
				3: { exports: { Bo: { get, post: noop, put: noop, patch: noop, del: noop } } },
				4: { get exports() { throw Error('unrelated'); } }
			}
		};
		const chunks = Object.assign([], {
			push(entry: [symbol[], object, (r: object) => void]) {
				entry[2](runtime);
				return Array.prototype.push.call(this, entry);
			}
		});
		const result = await run({}, { webpackChunkdiscord_app: chunks, Vencord: undefined });
		expect(chunks).toHaveLength(0);
		expect(noop).not.toHaveBeenCalled();
		expect(get.mock.calls).toEqual([[{ url: `/users/${user}/profile`, retries: 0 }]]);
		expect(JSON.parse(result.json).profile).toEqual({ id: user, username: 'me', bio: 'mine' });
	});

	it('projects the v2 wire shape, selecting equipped products, displayed and earned badges separately', async () => {
		const canary = 'do-not-share-this';
		const get = vi.fn().mockResolvedValue({ body: {
			user: {
				id: user, username: 'mine', global_name: 'Display', avatar: hash, email: canary,
				avatar_decoration_data: { id: 'dec', asset: hash, sku_id: '1', expires_at: 123 },
				collectibles: { nameplate: { sku_id: sku, asset: 'nameplates/spell/white_mana/', label: 'a11y', palette: 'berry' } },
				primary_guild: { identity_enabled: true, identity_guild_id: sku, tag: 'G', badge: hash },
				display_name_styles: { font_id: 3, effect_id: 2, colors: [0, 123] }
			},
			user_profile: {
				bio: 'hello\n||there||', theme_colors: [0, 1], accent_color: 0, banner: hash,
				collectibles: [{ type: 1, sku_id: '2' }, { type: 3, sku_id: '3' }, { type: 'future', id: '23', private: canary }],
				links: [{ label: 'Website', url: 'https://example.org' }, { label: 'Bad', url: 'https://test.org/?code=' + canary }]
			},
			connected_accounts: [
				{ type: 'github', name: 'public', id: '113', metadata: { key: canary } },
				{ type: 'example', name: canary, visibility: 0 }, { type: 'example', name: canary, visibility: 1, revoked: true }
			],
			badges: [{ id: 'quest_completed', description: 'A quest', icon: hash, token: canary }],
			session_id: canary, premium_since: '2026-07-01'
		} });
		const src = `${cdn}/assets/collectibles/flowers/intro.png`;
		const getProduct = vi.fn((id: string) => id === '2' ? {
			id: 'product2', name: 'Flowers', items: [{ type: 1, id: 'eff', skuId: '2', effects: [
				{ src, width: 12, duration: 2, loop: false, position: { x: -1, y: 2 }, private: canary },
				{ src: 'https://example.com/asset.gif' }
			] }, { type: 3, name: canary }]
		} : undefined);
		const getBadges = vi.fn(() => [
			{ badge_id: 14, owned: true, current_tier: 'g', tier_obtained_at: { g: '2026-01-02' },
				progress: [{ current: 2, threshold: 3 }], tiers: [{ key: 'g', requirements: [{ unit: 'quests', threshold: 2 }] }] },
			{ badge_id: 19, owned: true, hidden: true, rarity: 3 },
			{ badge_id: 21, owned: false, name: canary }, { badge_id: 20, name: canary },
			{ id: 'mismatch', owned: true, user_id: 'another', name: canary }
		]);
		const copy = vi.fn();
		const fetch = vi.fn();
		const result = await run({ UserStore: self, RestAPI: { get }, BadgeDirectoryStore: { getBadges },
			CollectiblesCategoryStore: { getProduct }, UserProfileStore: { getUserProfile: () => ({ pronouns: 'they' }) } },
		{ copy, fetch, GLOBAL_ENV: { BUILD_NUMBER: '695694' } });
		expect(getBadges).toHaveBeenCalledWith(user);
		expect(get).toHaveBeenCalledOnce();
		expect(fetch).not.toHaveBeenCalled();
		expect(copy).toHaveBeenCalledWith(result.json);
		expect(result.json).not.toContain(canary);
		const exported = JSON.parse(result.json);
		expect(exported).toMatchObject({ version: 2, user_id: user, source: { build_id: '695694' },
			profile: { id: user, bio: 'hello\n||there||', pronouns: 'they', avatar: hash, banner: hash, accent_color: 0 },
			appearance: { display_name_styles: { font_id: 3, effect_id: 2, colors: [0, 123] } },
			clan_badge: { guild_id: sku, tag: 'G', badge_url: `${cdn}/guild-tag-badges/${sku}/${hash}.png?size=32` },
			nameplate: { sku_id: sku, palette: 'berry', label: 'a11y' }, avatar_decoration: { id: 'dec', sku_id: '1', expires_at: 123 },
			profile_effect: { id: 'eff', product_id: 'product2', item_id: 'eff', sku_id: '2', effects: [{ src, loop: false, position: { x: -1, y: 2 } }] },
			profile_frame: { sku_id: '3' }, collectibles: [{ type: 'future', id: '23' }], nitro: { since: '2026-07-01' },
			connections: [{ type: 'github', name: 'public', id: '113', url: 'https://github.com/public' }],
			badges: [
				{ id: 'quest_completed', icon: hash, displayed: true, tier: 'g', unlocked_at: '2026-01-02', progress: 2,
					milestones: [{ tier: 'g', target: 2, unit: 'quests' }] },
				{ id: 'streaming', displayed: false, earned: true, rarity: 3 }
			], badge_directory: { displayed_ids: ['quest_completed'], earned_ids: ['quest_completed', 'streaming'] }
		});
		expect(exported.assets).toContainEqual(expect.objectContaining({ url: `${cdn}/media/v1/collectibles-shop/${sku}/video` }));
		expect(exported.assets).toContainEqual(expect.objectContaining({ variant: 'img.png' }));
		expect(reviewImport(result.json, user)).toEqual(exported);
	});

	it('only requests the badge catalog on opt-in and never claims the whole catalog', async () => {
		const get = vi.fn().mockResolvedValueOnce({ body: { user: { id: user } } }).mockResolvedValueOnce({ body: {
			badges: [{ badge_id: 17, name: 'Gifting', owned: false, tiers: [{ key: 'first', name: 'First' }] },
				{ id: 'uncertain' }, { id: 'owned', owned: true }], user_badges: [{ badge: { id: 'explicit' } }]
		} });
		const result = await run({ UserStore: self, RestAPI: { get } }, {}, script.replace('includeCatalog = false', 'includeCatalog = true'));
		expect(get.mock.calls).toEqual([[{ url: `/users/${user}/profile`, retries: 0 }], [{ url: '/users/@me/badges', retries: 0 }]]);
		const data = JSON.parse(result.json);
		expect(data.badge_directory.catalog).toHaveLength(4);
		expect(data.badge_directory.earned_ids).toEqual(['owned', 'explicit']);
		expect(data.badges).toHaveLength(2);
	});

	it('keeps the saved visible badge order without importing the private directory', async () => {
		const badges = ['hypesquad_house_2', 'game_time', 'premium_tenure_12_month_v2', 'streaming'];
		const result = await run({
			UserStore: self,
			UserProfileStore: { getUserProfile: () => ({ badges: badges.map(id => ({ id })) }) },
			BadgeDirectoryStore: { getBadges: () => [
				{ badge_id: 1, owned: true }, { badge_id: 20, owned: true },
				{ badge_id: 6, owned: true }, { badge_id: 19, owned: true, hidden: true },
				{ badge_id: 21, owned: false }
			] }
		});
		const data = reviewImport(result.json, user);
		const order = [badges[2], badges[1], badges[0]];
		expect(badgeChoices(data).map(b => b.id)).toEqual(order);
		expect(selected(data, ['badges']).badge_directory).toEqual({ displayed_ids: order });
		const edited = selected(data, ['badges'], [], [badges[0], badges[2]]);
		expect(edited.badge_directory).toEqual({ displayed_ids: [badges[0], badges[2]] });
		expect(edited.badges).toMatchObject([{ id: badges[0] }, { id: badges[2] }]);
		expect(edited).not.toHaveProperty('assets');
	});

	it('exports equipped layers with placement, timings and still image independently of assets', async () => {
		const glow = `${cdn}/assets/content/${'e'.repeat(64)}`;
		const shop = `${cdn}/media/v1/collectibles-shop/${sku}`;
		const result = await run({
			UserStore: self,
			UserProfileStore: { getUserProfile: () => ({ collectibles: [{ type: 1, skuId: user }, { type: 3, skuId: sku }] }) },
			CollectiblesCategoryStore: { getProduct: (id: string) => ({ items: id === sku ? [{
				type: 3, skuId: sku, innerWidth: 1200, overflowTop: 295, overflowBottom: 206, overflowHorizontal: 41,
				layers: [{ id: '123', type: 'staple', order: 'front', anchor: 'top' },
					{ id: '124', type: 'rail', order: 'back', anchor: 'center', responsive: true }]
			}] : [{
				type: 1, skuId: user, staticFrameSrc: `${glow}.png`,
				effects: [{ src: glow, start: 25, duration: 1000, loop: true, loopDelay: 100, zIndex: 3 }]
			}] }) }
		});
		const picked = selected(reviewImport(result.json, user), ['profile_frame', 'profile_effect']);
		expect(picked.assets).toBeUndefined();
		expect(picked.profile_frame).toMatchObject({
			inner_width: 1200, overflow_top: 295, overflow_horizontal: 41, overflow_bottom: 206,
			layers: [{ src: `${shop}/123/static`, type: 'staple', order: 'front', anchor: 'top' },
				{ src: `${shop}/124/static`, type: 'rail', order: 'back', anchor: 'center', responsive: true }]
		});
		expect(picked.profile_effect).toMatchObject({
			still: { src: `${glow}.png` }, effects: [{ src: glow, start: 25, duration: 1000, loop_delay: 100, z_index: 3 }]
		});
	});

	it('can recover the matching open card’s frame and effect when product details are missing', async () => {
		const avatar = { src: `${cdn}/avatars/${user}/${hash}.png` };
		const glow = `${cdn}/assets/content/${'e'.repeat(64)}`;
		const shop = `${cdn}/media/v1/collectibles-shop/${sku}`;
		const frame = {
			getAttribute: () => 'Snow',
			style: { getPropertyValue: (key: string) => key.endsWith('container-width') ? '1200' : '41' },
			querySelectorAll: () => [
				{ classList: ['staple_a', 'top_b', 'front_c'], src: `${shop}/100/static` },
				{ classList: ['rail_a', 'center_b', 'back_c'], querySelector: () => null,
					style: { backgroundImage: `url("${shop}/101/static")` } },
				{ classList: ['staple_a'], src: `${cdn}/media/v1/collectibles-shop/${user}/123/static` }
			]
		};
		const card = {
			querySelector: (selector: string) => selector.includes('profileFrame') ? frame : avatar,
			querySelectorAll: () => [{ src: glow }, { src: 'https://example.org/ignore.png' }]
		};
		const document = { querySelector: () => Object.assign(avatar, { closest: () => card }) };
		const client = { UserStore: self, UserProfileStore: { getUserProfile: () => ({
			profileFrame: { skuId: sku }, profileEffect: { skuId: user }
		}) } };
		const data = reviewImport((await run(client, { document })).json, user);
		expect(data.profile_frame).toMatchObject({ inner_width: 1200, layers: [
			{ src: `${shop}/100/static`, anchor: 'top' }, { src: `${shop}/101/static`, order: 'back' }
		] });
		expect(data.profile_effect).toMatchObject({ effects: [{ src: glow }] });
		card.querySelector = () => ({ src: 'someone else' });
		const other = JSON.parse((await run(client, { document })).json);
		expect(other.profile_frame.layers).toBeUndefined();
		expect(other.profile_effect.effects).toBeUndefined();
	});

	it('resolves an equipped item ID only when its public catalog match is unique', async () => {
		const products = new Map([
			['one', { skuId: sku, items: [{ type: 1, id: 'eff' }] }],
			['other', { skuId: '99', items: [{ type: 3, id: 'frame' }] }]
		]);
		const common = { UserStore: self, UserProfileStore: { getUserProfile: () => ({ profileEffectId: 'eff' }) },
			CollectiblesCategoryStore: { products } };
		const resolved = JSON.parse((await run(common)).json);
		expect(resolved.profile_effect.sku_id).toBe(sku);
		expect(resolved.profile_frame).toBeUndefined();
		products.set('bundle', { skuId: '43', items: [{ type: 1, id: 'eff' }] });
		const ambiguous = JSON.parse((await run(common)).json);
		expect(ambiguous.profile_effect).toEqual({ type: 'profile_effect', id: 'eff' });
	});

	it('returns the original JSON, logs it and offers a download even if both clipboard APIs fail', async () => {
		const fail = vi.fn().mockRejectedValue(Error('blocked'));
		const log = vi.fn();
		const anchor = { click: vi.fn(), download: '' };
		const result = await run({ UserStore: self, UserProfileStore: { getUserProfile: () => ({ bio: 'mine', userId: user,
			connectedAccounts: [{ type: 'example', name: 'ambiguous' }] }) } }, {
			copy: fail, console: { log, info: vi.fn() }, navigator: { clipboard: { writeText: fail } },
			document: { createElement: () => anchor }, Blob, setTimeout: (fn: () => void) => fn()
		});
		expect(fail).toHaveBeenCalledTimes(2);
		expect(log).toHaveBeenCalledWith(result.json);
		expect(anchor.download).toBe('statuscord-profile.json');
		expect(anchor.click).toHaveBeenCalledOnce();
		expect(JSON.parse(result.json).connections).toBeUndefined();
		expect(JSON.parse(result.json).profile.bio).toBe('mine');
	});

	it('optionally measures only CDN bytes, without following redirects or sending credentials', async () => {
		const fetch = vi.fn().mockResolvedValue(new Response('abc', { headers: { 'Content-Type': 'image/png', 'Content-Length': '3' } }));
		const result = await run({ UserStore: { getCurrentUser: () => ({ id: user, avatar: hash }) } }, {
			fetch, crypto, AbortSignal, createImageBitmap: () => ({ width: 4, height: 5, close: vi.fn() })
		}, script.replace('inspectAssets = false', 'inspectAssets = true'));
		expect(fetch).toHaveBeenCalledWith(`${cdn}/avatars/${user}/${hash}.png`, expect.objectContaining({ credentials: 'omit', redirect: 'error' }));
		expect(JSON.parse(result.json).assets[0]).toMatchObject({ width: 4, height: 5, mime_type: 'image/png', size: 3,
			sha256: 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad' });
	});

	it('fails closed on account change, wrong origin, mismatched profiles and sensitive text', async () => {
		const copy = vi.fn();
		const get = vi.fn();
		await expect(run({ UserStore: { getCurrentUser: () => ({ id: 'another' }) }, RestAPI: { get } }, { copy })).rejects.toThrow();
		await expect(run({ UserStore: self, RestAPI: { get } }, { copy, location: { origin: 'https://example.com' } })).rejects.toThrow();
		expect(get).not.toHaveBeenCalled();
		const account = { id: user };
		await expect(run({ UserStore: { getCurrentUser: () => account }, RestAPI: { get: async () => { account.id = 'another'; } } }, { copy })).rejects.toThrow();
		await expect(run({ UserStore: self, RestAPI: { get: async () => ({ body: { user: { id: 'another' } } }) } }, { copy })).rejects.toThrow();
		await expect(run({ UserStore: self, UserProfileStore: { getUserProfile: () => ({ bio: 'Bearer private-canary' }) } }, { copy })).rejects.toThrow();
		expect(copy).not.toHaveBeenCalled();
	});
});
