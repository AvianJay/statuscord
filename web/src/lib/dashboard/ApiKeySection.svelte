<script lang="ts">
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { kvExample } from '#lib/snippets.js';
	import CopyBlock from '#lib/components/CopyBlock.svelte';
	import type { Me } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	const saver = new SaveState();
	let newKey = $state<string | null>(null);
	let confirming = $state(false);

	let hasKey = $derived(Boolean(me.api_key_prefix));
	let example = $derived(kvExample(me.links, me.user.id, newKey ?? t.apiKey.keyPlaceholder));

	async function create() {
		if (hasKey && !confirming) {
			confirming = true;
			return;
		}
		confirming = false;
		await saver.run(async () => {
			const res = await api.createApiKey();
			newKey = res.key;
			if (session.me) session.me.api_key_prefix = res.key.slice(0, Math.min(8, res.key.length));
		}, t.apiKey.created);
	}

	async function revoke() {
		await saver.run(async () => {
			await api.deleteApiKey();
			newKey = null;
			if (session.me) session.me.api_key_prefix = null;
		}, t.apiKey.revoked);
	}
</script>

<section id="api-key" class="block" aria-labelledby="api-key-title">
	<div class="block-head">
		<h2 id="api-key-title">{t.dashboard.sections.apiKey}</h2>
		<p>{t.apiKey.lead}</p>
	</div>

	<div class="panel">
		<p class="state">
			{#if me.api_key_prefix}
				{@const [before, after] = t.apiKey.active.split('{prefix}')}
				{before}<code>{me.api_key_prefix}</code>{after}
			{:else}
				{t.apiKey.none}
			{/if}
		</p>

		{#if newKey}
			<div class="new-key">
				<CopyBlock title={t.apiKey.keyLabel} description={t.apiKey.showOnce} code={newKey} inline emphasis />
			</div>
		{/if}

		{#if confirming}
			<p class="callout warn" role="alert">{t.apiKey.regenerateWarning}</p>
		{/if}

		<div class="actions">
			<button type="button" class="btn {hasKey && !confirming ? '' : 'btn-primary'}" disabled={saver.saving} onclick={create}>
				{hasKey ? t.apiKey.regenerate : t.apiKey.create}
			</button>
			{#if confirming}
				<button type="button" class="btn btn-quiet" onclick={() => (confirming = false)}>{t.common.cancel}</button>
			{:else if hasKey}
				<button type="button" class="btn btn-danger" disabled={saver.saving} onclick={revoke}>{t.apiKey.revoke}</button>
			{/if}
		</div>
		<p class="status {saver.kind}" role="status" aria-live="polite">{saver.message}</p>

		<div class="kv">
			<h3>{t.apiKey.kvTitle}</h3>
			<p class="muted">{t.apiKey.kvBody}</p>
			<CopyBlock title="curl" code={example} />
			<p class="small muted">{t.apiKey.kvVisibility}</p>
		</div>
	</div>
</section>

<style>
	.state code {
		padding: 0.1rem 0.35rem;
		border-radius: var(--r-s);
		background: var(--ground-deep);
	}
	.new-key {
		margin-block: 1rem;
	}
	.actions {
		margin-top: 1rem;
	}
	.callout {
		margin-top: 1rem;
	}
	.status {
		font-size: var(--fs-small);
		color: var(--muted);
		min-height: 1.4em;
		margin-top: 0.5rem;
	}
	.status.saved {
		color: var(--ok);
	}
	.status.error {
		color: var(--danger);
	}
	.kv {
		display: grid;
		gap: 0.6rem;
		margin-top: 1.25rem;
		padding-top: 1.25rem;
		border-top: 1px solid var(--line);
	}
	h3 {
		font-size: var(--fs-body);
	}
</style>
