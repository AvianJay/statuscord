<script lang="ts">
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { copyText } from '#lib/clipboard.js';
	import type { DiscordImport, Me } from '#lib/types.js';
	import WidgetArranger from '#lib/studio/WidgetArranger.svelte';
	import { available, badgeChoices, hasArtwork, MAX_IMPORT, reviewImport, reviewValue, selected, type ImportField } from './import.js';
	import script from './self-export.js.txt?raw';

	let { me }: { me: Me } = $props();
	const i = $derived(t.importer);
	const saver = new SaveState();
	let includeCatalog = $state(false);
	let inspectAssets = $state(false);
	let snippet = $derived(script.replace('__STATUSCORD_USER_ID__', me.user.id)
		.replace('const includeCatalog = false', `const includeCatalog = ${includeCatalog}`)
		.replace('const inspectAssets = false', `const inspectAssets = ${inspectAssets}`));
	let feedback = $state('');
	let raw = $state('');
	let review = $state<DiscordImport | null>(null);
	let fields = $state<ImportField[]>([]);
	let excluded = $state<string[]>([]);
	let badgeOrder = $state<string[]>([]);
	let keys = $derived(review ? available(review) : []);
	let allPicked = $derived(keys.length > 0 && keys.every(k => fields.includes(k)));
	let badges = $derived(review ? badgeChoices(review) : []);
	let picked = $derived(review && selected(review, fields, excluded, badgeOrder));
	let canSave = $derived(picked && Object.keys(picked).some(k => !['version', 'user_id', 'generated_at', 'source'].includes(k)));

	function reset() {
		review = null;
		fields = [];
		excluded = [];
	}
	async function openFile(file?: File) {
		if (!file) return;
		reset();
		raw = '';
		if (file.size > MAX_IMPORT) return saver.fail(i.oversize);
		try {
			raw = await file.text();
			inspect();
		} catch {
			saver.fail(i.invalid);
		}
	}
	function inspect() {
		reset();
		saver.reset();
		try {
			review = reviewImport(raw, me.user.id);
			badgeOrder = badgeChoices(review).map(b => b.id);
		} catch (error) {
			saver.fail(error instanceof Error ? error.message : i.invalid);
		}
	}

	async function commit() {
		if (!picked || !canSave) return;
		const value = picked;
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
			<p class="muted small">{i.limits}</p>
			<label><input type="checkbox" bind:checked={includeCatalog} /> {i.catalog}</label>
			<label><input type="checkbox" bind:checked={inspectAssets} /> {i.assets}</label>
			<pre>{snippet}</pre>
			<button class="btn" onclick={async () => feedback = await copyText(snippet) ? t.common.copied : t.common.copyFailed}>{i.copy}</button>
			<span role="status">{feedback}</span>
		</details>
		<label>{i.open} <input type="file" accept=".json,application/json" disabled={saver.saving}
			onchange={(e) => { void openFile(e.currentTarget.files?.[0]); e.currentTarget.value = ''; }} /></label>
		<div class="field">
			<label for="self-data">{i.paste}</label>
			<textarea id="self-data" rows="4" maxlength="98304" autocomplete="off" spellcheck="false"
				bind:value={raw} oninput={reset} disabled={saver.saving}></textarea>
		</div>
		<button type="button" class="btn" disabled={!raw.trim() || saver.saving} onclick={inspect}>{i.review}</button>
		{#if review}
			<h3>{i.select}</h3>
			<label class="select-all"><input type="checkbox"
				bind:checked={() => allPicked, on => fields = on ? [...keys] : []}
				bind:indeterminate={() => fields.length > 0 && !allPicked, () => {}} /> {i.selectAll}</label>
			{#each keys as key (key)}
				{@const value = reviewValue(review, key)}
				<div class="item">
					<label><input type="checkbox" bind:group={fields} value={key} /> {i.fields[key]}</label>
					{#if key === 'badges' && review.version === 2}
						{#if fields.includes(key)}
							<p class="small muted">{i.badgeOrder}</p>
							<WidgetArranger available={badges} bind:widgets={badgeOrder} />
						{/if}
						<details><summary>{i.review}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
					{:else if Array.isArray(value) && ['connections','connected_accounts','links','badges','collectibles'].includes(key)}
						<div class="rows">
							{#each value as row, index}
								{#if fields.includes(key)}
									<label class="small"><input type="checkbox" bind:group={excluded} value={`${key}:${index}`} /> {i.omit} {index + 1}</label>
								{/if}
								<pre>{JSON.stringify(row, null, 2)}</pre>
							{/each}
						</div>
					{:else}
						{#if (key === 'profile_frame' || key === 'profile_effect') && !hasArtwork(value)}
							<p class="small">{i.missingArt}</p>
						{/if}
						<pre>{JSON.stringify(value, null, 2)}</pre>
					{/if}
				</div>
			{/each}
			<p class="small">{i.warning}</p><p class="muted small">{i.visibility}</p>
			<button class="btn btn-primary" onclick={commit} disabled={!canSave || saver.saving}>{i.save}</button>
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
	label { display: block; }
	input[type=file] { display: block; max-width: 100%; }
	.select-all { padding-bottom: .6rem; border-bottom: 1px solid var(--line); }
	.rows { max-height: 24rem; overflow: auto; }
	details p { margin: .7rem 0; }
	pre { max-height: 14rem; font-size: var(--fs-small); overflow: auto; white-space: pre-wrap;
		overflow-wrap: anywhere; padding: .7rem; border-radius: var(--r-m); background: var(--ground-deep); }
	.item pre { max-height: 9rem; margin: .25rem 0; }
	.failure { color: var(--danger); }
</style>
