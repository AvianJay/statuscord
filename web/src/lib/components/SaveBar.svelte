<script lang="ts">
	import type { SaveState } from '#lib/saving.svelte.js';
	import { t } from '#lib/i18n/index.js';

	interface Props {
		saver: SaveState;
		dirty: boolean;
		label: string;
		onsave: () => void;
		ondiscard?: () => void;
		blocked?: boolean;
	}

	let { saver, dirty, label, onsave, ondiscard, blocked = false }: Props = $props();
</script>

<div class="savebar" class:dirty>
	<div class="actions">
		<button type="button" class="btn btn-primary" disabled={!dirty || saver.saving || blocked} onclick={onsave}>
			{saver.saving ? t.common.saving : label}
		</button>
		{#if dirty && ondiscard && !saver.saving}
			<button type="button" class="btn btn-quiet" onclick={ondiscard}>{t.common.discard}</button>
		{/if}
	</div>
	<p class="status {saver.kind}" role="status" aria-live="polite">
		{#if saver.message}
			{saver.message}
		{:else if dirty}
			<span class="dot" aria-hidden="true"></span>{t.common.unsaved}
		{/if}
	</p>
</div>

<style>
	.savebar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem 1rem;
		padding-top: 1rem;
		margin-top: 0.5rem;
		border-top: 1px solid var(--line);
	}
	.status {
		color: var(--muted);
		font-size: var(--fs-small);
		display: flex;
		align-items: center;
		gap: 0.45rem;
		min-height: 1.5em;
	}
	.status.saved {
		color: var(--ok);
	}
	.status.error {
		color: var(--danger);
	}
	.dot {
		width: 0.5rem;
		height: 0.5rem;
		border-radius: 50%;
		background: var(--signal);
	}
</style>
