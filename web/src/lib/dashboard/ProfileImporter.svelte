<script lang="ts">
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { copyText } from '#lib/clipboard.js';
	import type { DiscordImport, Me } from '#lib/types.js';
	import { available, reviewImport, selected, type ImportField } from './import.js';
	import script from './self-export.js.txt?raw';

	let { me }: { me: Me } = $props();
	const i = t.importer;
	const saver = new SaveState();
	let snippet = $derived(script.replace('__STATUSCORD_USER_ID__', me.user.id));
	let feedback = $state('');
	let raw = $state('');
	let review = $state<DiscordImport | null>(null);
	let fields = $state<ImportField[]>([]);

	function reset() {
		review = null;
		fields = [];
	}
	function inspect() {
		reset();
		saver.reset();
		try {
			review = reviewImport(raw, me.user.id);
		} catch (error) {
			saver.fail(error instanceof Error ? error.message : i.invalid);
		}
	}

	async function commit() {
		if (!review || !fields.length) return;
		const value = selected(review, fields);
		await saver.run(async () => {
			const imported = await api.putImport(value);
			if (session.me) session.me.profile_import = imported;
			raw = '';
			reset();
		}, i.saved);
	}

	async function remove() {
		await saver.run(async () => {
			await api.deleteImport();
			if (session.me) session.me.profile_import = null;
			reset();
			raw = '';
		}, i.removed);
	}
</script>

<section class="block" id="import" aria-labelledby="import-title">
	<div class="block-head"><h2 id="import-title">{i.title}</h2><p>{i.lead}</p></div>
	<div class="panel importer">
		{#if me.profile_import}
			<details>
				<summary>{i.savedFields}</summary>
				<pre>{JSON.stringify(me.profile_import, null, 2)}</pre>
				<button class="btn btn-danger" disabled={saver.saving} onclick={remove}>{i.remove}</button>
			</details>
		{/if}
		<details>
			<summary>{i.method}</summary>
			<p>{i.how}</p>
			<pre>{snippet}</pre>
			<button class="btn" onclick={async () => feedback = await copyText(snippet) ? t.common.copied : t.common.copyFailed}>{i.copy}</button>
			<span role="status">{feedback}</span>
			<p class="muted small">{i.limits}</p>
		</details>
		<div class="field">
			<label for="self-data">{i.paste}</label>
			<textarea id="self-data" rows="4" maxlength="98304" autocomplete="off" spellcheck="false"
				bind:value={raw} oninput={reset} disabled={saver.saving}></textarea>
		</div>
		<button type="button" class="btn" disabled={!raw.trim() || saver.saving} onclick={inspect}>{i.review}</button>
		{#if review}
			<h3>{i.select}</h3>
			{#each available(review) as key (key)}
				<div class="item">
					<label><input type="checkbox" bind:group={fields} value={key} /> {i.fields[key]}</label>
					<pre>{JSON.stringify(review[key], null, 2)}</pre>
				</div>
			{/each}
			<p class="small">{i.warning}</p><p class="muted small">{i.visibility}</p>
			<button class="btn btn-primary" onclick={commit} disabled={!fields.length || saver.saving}>{i.save}</button>
		{/if}
		{#if saver.message}
			<p role="status" class:failure={saver.kind === 'error'}>{saver.message}</p>
		{/if}
	</div>
</section>

<style>
	.importer { display: grid; grid-template-columns: minmax(0,1fr); gap: .9rem; min-width: 0; }
	button { justify-self: start; }
	summary, label { font-weight: 650; cursor: pointer; }
	details p { margin: .7rem 0; }
	pre { max-height: 14rem; font-size: var(--fs-small); overflow: auto; white-space: pre-wrap;
		overflow-wrap: anywhere; padding: .7rem; border-radius: var(--r-m); background: var(--ground-deep); }
	.item pre { max-height: 9rem; margin: .25rem 0; }
	.failure { color: var(--danger); }
</style>
