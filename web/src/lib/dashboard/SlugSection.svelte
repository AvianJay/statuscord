<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { normalizeSlug, slugProblem } from '#lib/validation.js';
	import CopyBlock from '#lib/components/CopyBlock.svelte';
	import type { Me } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	const saver = new SaveState();
	let value = $state(untrack(() => me.slug ?? ''));
	let touched = $state(false);

	let normalized = $derived(normalizeSlug(value));
	let problem = $derived(normalized ? slugProblem(normalized) : null);
	let dirty = $derived(normalized !== (me.slug ?? ''));
	let base = $derived.by(() => {
		try {
			return new URL(me.links.profile_by_id).origin;
		} catch {
			return '';
		}
	});
	let message = $derived(
		problem === 'reserved' ? t.slug.reserved : problem === 'numeric' ? t.slug.numeric : problem ? t.slug.invalid : ''
	);

	async function save(next: string | null) {
		touched = true;
		if (next && slugProblem(next)) return;
		await saver.run(
			async () => {
				const res = await api.putSlug(next);
				if (session.me) {
					session.me.slug = res.slug;
					session.me.links = res.links;
				}
				value = res.slug ?? '';
				touched = false;
			},
			next ? t.common.saved : t.slug.cleared
		);
	}
</script>

<section id="slug" class="block" aria-labelledby="slug-title">
	<div class="block-head">
		<h2 id="slug-title">{t.dashboard.sections.slug}</h2>
		<p>{t.slug.lead}</p>
	</div>

	<div class="panel">
		<form
			class="field"
			onsubmit={(e) => {
				e.preventDefault();
				save(normalized || null);
			}}
		>
			<label for="slug-input">{t.slug.label}</label>
			<div class="slug-input">
				<!-- RTL clips the start of a long host; <bdi> keeps "host/@" in LTR order so "/@" stays at the end. -->
				<span class="prefix" aria-hidden="true"><bdi>{base.replace(/^https?:\/\//, '')}/@</bdi></span>
				<input
					id="slug-input"
					type="text"
					bind:value
					oninput={() => (touched = true)}
					maxlength="40"
					autocomplete="off"
					autocapitalize="none"
					spellcheck="false"
					aria-describedby="slug-help{touched && message ? ' slug-error' : ''}"
					aria-invalid={touched && message ? 'true' : undefined}
				/>
			</div>
			<p class="hint" id="slug-help">{t.slug.help}</p>
			{#if touched && message}<p class="error" id="slug-error">{message}</p>{/if}
			<div class="actions">
				<button type="submit" class="btn btn-primary" disabled={!dirty || !normalized || !!problem || saver.saving}>
					{t.slug.save}
				</button>
				{#if me.slug}
					<button type="button" class="btn btn-quiet" disabled={saver.saving} onclick={() => save(null)}>
						{t.slug.clear}
					</button>
				{/if}
				<p class="status {saver.kind}" role="status" aria-live="polite">{saver.message}</p>
			</div>
		</form>

		<div class="links">
			<h3>{t.slug.yourLinks}</h3>
			<CopyBlock title={t.slug.profile} code={me.links.profile} inline />
			{#if me.links.profile !== me.links.profile_by_id}
				<CopyBlock title={t.slug.profileById} code={me.links.profile_by_id} inline />
			{/if}
			{#if !me.public}<p class="hint">{t.slug.unpublishedHint}</p>{/if}
		</div>
	</div>
</section>

<style>
	.slug-input {
		display: flex;
		align-items: center;
		border: 1px solid var(--line-strong);
		border-radius: var(--r-m);
		background: var(--ground-deep);
		overflow: hidden;
	}
	.slug-input:focus-within {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}
	/* The prefix keeps its full width and only shrinks (from the left, with an ellipsis) when the
	   input would otherwise drop below 8 characters. */
	.prefix {
		flex: 0 1 auto;
		min-width: 0;
		padding-left: 0.75rem;
		color: var(--muted);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		direction: rtl;
		font-family: var(--font-code);
		font-size: 0.875rem;
	}
	.slug-input input {
		flex: 1 0 8ch;
		width: auto;
		min-width: 0;
		border: 0;
		border-radius: 0;
		padding-left: 0.1rem;
		background: transparent;
		font-family: var(--font-code);
	}
	.slug-input input:focus-visible {
		outline: none;
	}
	.hint {
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.error {
		color: var(--danger);
		font-size: var(--fs-small);
	}
	.actions {
		margin-top: 0.5rem;
	}
	.status {
		font-size: var(--fs-small);
		color: var(--muted);
	}
	.status.saved {
		color: var(--ok);
	}
	.status.error {
		color: var(--danger);
	}
	.links {
		display: grid;
		gap: 0.9rem;
		margin-top: 1.5rem;
		padding-top: 1.25rem;
		border-top: 1px solid var(--line);
	}
	h3 {
		font-size: var(--fs-body);
	}
</style>
