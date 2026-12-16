<script lang="ts">
	import type { ComponentPreview } from '#lib/types.js';
	import { intToHex } from '#lib/color.js';
	import { fmt, t } from '#lib/i18n/index.js';

	let { preview }: { preview: ComponentPreview } = $props();
	const i = t.builder;
	const block = $derived(preview.payload?.component);
	const budget = $derived(preview.budget);
	const names = (values: string[]) => values.map(id => i.modules[id as keyof typeof i.modules] ?? id).join(', ');

	// Display a small safe subset. No innerHTML and no click-through links in a draft.
	function tokens(line: string) {
		return line.split(/(<a?:\w{2,32}:\d{17,20}>|<t:\d+:R>|\*\*[^*]+\*\*)/g).map(value => {
			const emoji = /^<(a?):(\w{2,32}):(\d{17,20})>$/.exec(value);
			const time = /^<t:(\d+):R>$/.exec(value);
			if (emoji) return { image: 'https://cdn.discordapp.com/emojis/' + emoji[3] + (emoji[1] ? '.gif' : '.png'), value: emoji[2] };
			if (time) return { value: new Date(Number(time[1]) * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) };
			if (value.startsWith('**') && value.endsWith('**')) return { bold: true, value: value.slice(2, -2) };
			return { value: value.replace(/\\([^\s])/g, '$1') };
		});
	}
</script>

{#snippet text(content: string)}
	{#each content.split('\n') as line}
		<div class:headline={line.startsWith('## ')} class:meta={line.startsWith('-# ')} class:quote={line.startsWith('> ')}>
			{#each tokens(line.replace(/^(?:##|-#|>) /, '')) as part}
				{#if part.image}<img class="emote" src={part.image} alt={part.value} referrerpolicy="no-referrer" />
				{:else if part.bold}<strong>{part.value}</strong>
				{:else}{part.value}{/if}
			{/each}
		</div>
	{/each}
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
				<div class="buttons">{#each row.components as button}
					<span title={button.url}>
						{#if button.emoji?.id && /^\d{17,20}$/.test(button.emoji.id)}<img class="emote" src={'https://cdn.discordapp.com/emojis/' + button.emoji.id + (button.emoji.animated ? '.gif' : '.png')} alt={button.label ? '' : button.emoji.name} referrerpolicy="no-referrer" />
						{:else if button.emoji}{button.emoji.name}{/if}
						{button.label ?? ''} ↗</span>
				{/each}</div>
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
	.meta { color: #c4c8d2; font-size: .81rem; }
	.quote { border-left: 3px solid #777d85; padding-left: .6rem; }
	.emote { height: 1.25rem; vertical-align: middle; }
	.banner { width: 100%; border-radius: .4rem; max-height: 12rem; object-fit: cover; }
	.identity { display: grid; grid-template-columns: minmax(0, 1fr) 3.5rem; gap: .6rem; }
	.thumb { width: 100%; aspect-ratio: 1; border-radius: .5rem; object-fit: cover; }
	.buttons { display: flex; gap: .4rem; flex-wrap: wrap; }
	.buttons span { font-weight: 650; font-size: .83rem; border-radius: .4rem; padding: .4rem .6rem; background: #414552; }
	.meter { border-radius: 1rem; overflow: hidden; background: var(--raised); }
	.meter div { background: var(--signal); height: .25rem; transition: width .15s; }
</style>
