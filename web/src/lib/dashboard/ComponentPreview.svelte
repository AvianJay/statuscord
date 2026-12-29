<script lang="ts">
	import type { ComponentPreview, EmbedLink, EmbedMenu } from '#lib/types.js';
	import { intToHex } from '#lib/color.js';
	import { fmt, language, t } from '#lib/i18n/index.js';

	let { preview }: { preview: ComponentPreview } = $props();
	const i = $derived(t.builder);
	const block = $derived(preview.payload?.component);
	const budget = $derived(preview.budget);
	let menuOpen = $state(false);
	const names = (values: string[]) => values.map(id => i.modules[id as keyof typeof i.modules] ?? id).join(', ');

	// Display a small safe subset. No innerHTML and no click-through links in a draft.
	const inline = /(\\\S|<a?:\w{2,32}:\d{17,20}>|<t:\d+:R>|`[^`]+`|\|\||\[[^\]]+\]\(https:\/\/(?:[^\s()]|\([^\s()]*\))+\)|<https:\/\/[^\s<>]+>|https:\/\/[^\s<>|]+|\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|\*[^*]+\*|\b_[^_]+_\b)/g;
	function token(value: string) {
		const emoji = /^<(a?):(\w{2,32}):(\d{17,20})>$/.exec(value);
		const time = /^<t:(\d+):R>$/.exec(value);
		const link = /^\[([^\]]+)\]\((https:\/\/.+)\)$/.exec(value);
		if (emoji) return { image: 'https://cdn.discordapp.com/emojis/' + emoji[3] + (emoji[1] ? '.gif' : '.png'), value: emoji[2] };
		if (time) return { value: new Date(Number(time[1]) * 1000).toLocaleTimeString(language.current, { hour: '2-digit', minute: '2-digit' }) };
		if (link) return { url: link[2], value: link[1] };
		if (value.startsWith('https://')) return { url: value, value };
		if (value.startsWith('<https://')) return { url: value.slice(1, -1), value: value.slice(1, -1) };
		for (const marker of ['**', '__', '~~', '`', '*', '_']) {
			if (value.length > marker.length * 2 && value.startsWith(marker) && value.endsWith(marker)) {
				return { marker, value: value.slice(marker.length, -marker.length) };
			}
		}
		return { value: value.replace(/\\([^\s])/g, '$1') };
	}

	function lines(content: string) {
		let spoiler = false;
		return content.split('\n').map(line => {
			const prefix = /^(#{1,3}|-#|>) /.exec(line);
			const parts = line.slice(prefix?.[0].length ?? 0).split(inline).flatMap(value => {
				if (!value) return [];
				if (value === '||') {
					spoiler = !spoiler;
					return [];
				}
				return [{ ...token(value), spoiler }];
			});
			return { prefix: prefix?.[1], parts };
		});
	}
</script>

{#snippet text(content: string)}
	{#each lines(content) as line}
		<div class="line" class:headline={line.prefix?.startsWith('#')} class:meta={line.prefix === '-#'} class:quote={line.prefix === '>'}>
			{#each line.parts as part}
				<span class:spoiler={part.spoiler}>
					{#if part.image}<img class="emote" src={part.image} alt={part.value} referrerpolicy="no-referrer" />
					{:else if part.url}<span class="link" title={part.url}>{part.value}</span>
					{:else if part.marker === '**'}<strong>{part.value}</strong>
					{:else if part.marker === '__'}<u>{part.value}</u>
					{:else if part.marker === '~~'}<s>{part.value}</s>
					{:else if part.marker === '`'}<code>{part.value}</code>
					{:else if part.marker}<em>{part.value}</em>
					{:else}{part.value}{/if}
				</span>
			{/each}
		</div>
	{/each}
{/snippet}

{#snippet face(link: EmbedLink)}
	{#if link.emoji?.id && /^\d{17,20}$/.test(link.emoji.id)}<img class="emote" src={'https://cdn.discordapp.com/emojis/' + link.emoji.id + (link.emoji.animated ? '.gif' : '.png')} alt={link.label ? '' : link.emoji.name} referrerpolicy="no-referrer" />
	{:else if link.emoji}{link.emoji.name}{/if}
	{#if link.label}{link.label} ↗{/if}
{/snippet}

{#if block}
	<article style:border-left-color={intToHex(block.accent_color ?? null, '#5865f2')} aria-label={i.preview}>
		{#each block.components as row}
			{#if row.type === 12}
				{#each row.items as item}
					<img class="banner" src={item.media.url} alt={i.modules.banner} referrerpolicy="no-referrer" />
				{/each}
			{:else if row.type === 9}
				<div class="identity">
					<div>{#each row.components as line}{@render text(line.content)}{/each}</div>
					<img class="thumb" src={row.accessory.media.url} alt="" referrerpolicy="no-referrer" />
				</div>
			{:else if row.type === 10}
				<div>{@render text(row.content)}</div>
			{:else if row.type === 1}
				{@const menu = row.components.find((item): item is EmbedMenu => item.type === 25)}
				<div>
					<div class="buttons">{#each row.components as button}
						{#if button.type === 25}
							<button type="button" aria-label={i.menu} aria-expanded={menuOpen} onclick={() => (menuOpen = !menuOpen)}>•••</button>
						{:else}<span title={button.url}>{@render face(button)}</span>{/if}
					{/each}</div>
					{#if menu && menuOpen}
						<div class="menu">{#each menu.groups as group}
							<ul>{#each group.components as item}<li title={item.url}>{@render face(item)}</li>{/each}</ul>
						{/each}</div>
					{/if}
				</div>
			{/if}
		{/each}
	</article>
	<div class="meter"><div style:width={(budget.bytes / 30) + '%'}></div></div>
	<p class="small muted">{fmt(i.count, { bytes: budget.bytes, components: budget.components, media: budget.media })}</p>
	{#if budget.reduced.length}<p class="small">{fmt(i.reduced, { modules: names(budget.reduced) })}</p>{/if}
	{#if budget.omitted.length}<p class="small">{fmt(i.omitted, { modules: names(budget.omitted) })}</p>{/if}
{:else}
	<p class="callout warn">{i.fallback}</p>
{/if}

<style>
	article { background: #23262e; color: #f4f5f7; padding: .9rem; border-radius: .55rem;
		border-left: 4px solid; display: grid; gap: .7rem; min-width: 0;
		grid-template-columns: minmax(0, 1fr); font-size: .91rem; overflow-wrap: anywhere; }
	.headline { font-size: 1.25rem; font-weight: 750; }
	.line { white-space: pre-wrap; min-height: 1lh; }
	.link { color: #74baff; }
	.spoiler:not(:hover) { background: #111217; border-radius: .25rem; color: transparent; }
	.spoiler:not(:hover) > * { visibility: hidden; }
	.meta { color: #c4c8d2; font-size: .81rem; }
	.quote { border-left: 3px solid #777d85; padding-left: .6rem; }
	.emote { height: 1.25rem; vertical-align: middle; }
	.banner { width: 100%; border-radius: .4rem; max-height: 12rem; object-fit: cover; }
	.identity { display: grid; grid-template-columns: minmax(0, 1fr) 3.5rem; gap: .6rem; }
	.thumb { width: 100%; aspect-ratio: 1; border-radius: .5rem; object-fit: cover; }
	.buttons { display: flex; gap: .4rem; flex-wrap: wrap; }
	.buttons span, .buttons button { font-weight: 650; font-size: .83rem; border-radius: .4rem; padding: .4rem .6rem; background: #414552; }
	.buttons button { border: 0; color: inherit; font-family: inherit; cursor: pointer; }
	.menu { width: fit-content; max-width: 100%; margin-top: .4rem; padding: .2rem .8rem; border: 1px solid #414552; border-radius: .5rem; background: #2b2e37; font-size: .83rem; font-weight: 650; }
	.menu ul { list-style: none; margin: 0; padding: .3rem 0; }
	.menu ul + ul { border-top: 1px solid #414552; }
	.menu li { padding: .3rem 0; }
	.meter { border-radius: 1rem; overflow: hidden; background: var(--raised); }
	.meter div { background: var(--signal); height: .25rem; transition: width .15s; }
</style>
