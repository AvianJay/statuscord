<script lang="ts">
	import { fmt, language, t } from '#lib/i18n/index.js';
	import { apiHost, buildSnippets } from '#lib/snippets.js';
	import CopyBlock from '#lib/components/CopyBlock.svelte';
	import type { Me } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	let snippets = $derived(
		buildSnippets({
			links: me.links,
			locale: language.current,
			userId: me.user.id,
			name: me.profile.display_name || me.user.display_name,
			pngEnabled: me.png_enabled,
			altCard: t.integrations.altCard,
			altBadge: t.integrations.altBadge,
			iframeTitle: t.integrations.iframeTitle
		})
	);
	let host = $derived(apiHost(me.links));
</script>

<section id="integrations" class="block" aria-labelledby="integrations-title">
	<div class="block-head">
		<h2 id="integrations-title">{t.dashboard.sections.integrations}</h2>
		<p>{t.integrations.lead}</p>
	</div>

	{#if !me.public}
		<p class="callout warn small">{t.integrations.unpublished}</p>
	{/if}

	<div class="snippets">
		{#each snippets as snippet (snippet.id)}
			{@const [title, description] = t.integrations.snippets[snippet.id]}
			<CopyBlock {title} {description} code={snippet.code} emphasis={snippet.id === 'png'} />
		{/each}
	</div>

	<aside class="lanyard" aria-labelledby="lanyard-title">
		<h3 id="lanyard-title">{t.integrations.lanyardTitle}</h3>
		<p>{fmt(t.integrations.lanyardBody, { host })}</p>
	</aside>

	<div class="other">
		<h3>{t.integrations.otherLinks}</h3>
		<CopyBlock title={t.integrations.snapshot} code={me.links.api_snapshot} inline />
		<CopyBlock title={t.integrations.componentEmbed} code={me.links.component_embed} inline />
	</div>
</section>

<style>
	.snippets {
		display: grid;
		gap: 1.25rem;
	}
	@media (min-width: 64rem) {
		.snippets {
			grid-template-columns: 1fr 1fr;
			align-items: start;
		}
		.snippets > :global(:last-child) {
			grid-column: 1 / -1;
		}
	}
	.lanyard {
		display: grid;
		gap: 0.35rem;
		padding: 1rem 1.1rem;
		border: 1px dashed var(--line-strong);
		border-radius: var(--r-m);
	}
	.lanyard p {
		color: var(--muted);
	}
	h3 {
		font-size: var(--fs-body);
	}
	.other {
		display: grid;
		gap: 0.9rem;
	}
</style>
